"""스킬의 글이 새 일지를 말하는지 검사한다. Spec 03의 AC-31.1 ~ AC-31.4, AC-31.6 ~ AC-31.10, AC-32.7, AC-33.1 ~ AC-33.3. ADR-0005의 규칙 10.

스킬의 글의 요구다 (Spec 03의 "받아들인 한계" 4번). 글에 그 문장이 있는지 본다. 모델의 행동은 보지 않는다.
"""
import fnmatch
import re
import subprocess
import unittest

import support

ROOT = support.ROOT
TSTACK = ROOT / "plugins" / "tstack"
T_MODE = TSTACK / "skills" / "t-mode"
FORMAT = T_MODE / "references" / "journal-format.md"
WRAP_UP = T_MODE / "playbooks" / "wrap-up.md"
RULES = T_MODE / "references" / "project-rules.md"
REFLECT = TSTACK / "skills" / "t-reflect" / "SKILL.md"
NEW_PATH = "`docs/journal/YYYY-MM-DD-<슬라이스>.md`"
OLD_PATH = "`docs/journal/YYYY-MM-DD.md`"


def text(path):
    return path.read_text(encoding="utf-8")


def rule_block():
    return re.search(r"```markdown\n(.*?)```", text(RULES), re.S).group(1)


class JournalFormat(unittest.TestCase):
    def assert_says(self, id_, path, *phrases):
        body = text(path)
        missing = [p for p in phrases if p not in body]
        self.assertEqual([], missing, "%s: %s에 이 문장이 없다: %s" % (id_, path.relative_to(ROOT), missing))

    def test_ac31_1_file_is_date_dash_slice(self):
        line = next((l for l in text(FORMAT).splitlines() if l.startswith("- 파일:")), "")
        self.assertIn(NEW_PATH, line, "AC-31.1: 일지의 형식의 '- 파일:' 줄이 새 일지의 경로를 말해야 한다: %s" % line)

    def test_ac31_2_steps_are_numbered_per_slice(self):
        self.assert_says("AC-31.2", FORMAT, "스텝의 번호는 슬라이스마다 1부터 센다")

    def test_ac31_3_other_slice_steps_are_named_with_the_slice(self):
        self.assert_says("AC-31.3", FORMAT, "`<슬라이스> 스텝 <번호>`")

    def test_ac31_4_steps_outside_a_slice_go_to_the_session_slice(self):
        self.assert_says("AC-31.4", FORMAT, "슬라이스에 속하지 않는 스텝", "세션의 슬라이스의 일지에 쓴다")

    def test_ac31_6_session_slice_comes_from_the_branch_journals(self):
        self.assert_says("AC-31.6", FORMAT, "scripts/tstack-check.py slice", "이 브랜치가 쓴 일지")

    def test_adr0005_10_first_step_runs_the_slice_command(self):
        self.assert_says("ADR-0005 규칙 10", FORMAT, "세션의 첫 스텝에서 `scripts/tstack-check.py slice`를 돌린다")

    def test_ac31_7_ask_the_user_when_undecided(self):
        self.assert_says("AC-31.7", FORMAT, "사용자에게 세션의 슬라이스를 묻는다", "사용자는 슬라이스 하나를 고른다")

    def test_ac31_8_previous_journal_link_is_the_same_slice(self):
        self.assert_says("AC-31.8", FORMAT, "같은 슬라이스의 앞의 일지의 링크")

    def test_ac33_1_old_journals_are_journals(self):
        self.assert_says("AC-33.1", FORMAT, "옛 일지(" + OLD_PATH + ")도 일지다", "옛 일지와 새 일지를 모두 읽는다")


class OtherTexts(unittest.TestCase):
    def test_ac31_9_rule_block_names_the_new_path(self):
        block = rule_block()
        self.assertIn(NEW_PATH, block, "AC-31.9: 규칙의 블록이 새 일지의 경로를 적어야 한다")
        self.assertNotIn(OLD_PATH, block, "AC-31.9: 규칙의 블록에 옛 경로가 남아 있다")

    def test_ac32_7_wrap_up_runs_journal_with_slice(self):
        self.assertIn(
            "scripts/tstack-check.py journal --slice <세션의 슬라이스>", text(WRAP_UP),
            "AC-32.7: 마무리의 playbook의 journal의 명령에 --slice가 없다",
        )

    def test_ac33_2_reflect_reads_old_and_new_journals(self):
        body = text(REFLECT)
        glob = re.search(r"`(docs/journal/[^`]*)`", body)
        self.assertIsNotNone(glob, "AC-33.2: t-reflect가 일지의 범위를 적지 않는다")
        for name in ("docs/journal/2026-11-20.md", "docs/journal/2026-12-09-03-journal-by-slice.md"):
            self.assertTrue(fnmatch.fnmatch(name, glob.group(1)), "AC-33.2: t-reflect의 범위 %s가 %s를 읽지 않는다" % (glob.group(1), name))
        self.assertIn("옛 일지와 새 일지를 모두", body, "AC-33.2: t-reflect가 옛 일지와 새 일지를 모두 읽는다고 말해야 한다")

    def test_adr0005_3_slice_is_listed_with_the_other_commands(self):
        places = {
            "t-mode/SKILL.md": (T_MODE / "SKILL.md", "- `slice`:"),
            "README.md": (TSTACK / "README.md", "`journal`, `slice`, `self`"),
            "GUIDE.md의 표": (TSTACK / "GUIDE.md", "| `slice` |"),
            "GUIDE.md의 구조": (TSTACK / "GUIDE.md", "trace, keywords, journal, slice, self"),
        }
        missing = [name for name, (path, phrase) in places.items() if phrase not in text(path)]
        self.assertEqual([], missing, "ADR-0005 규칙 3: 검사의 명령의 목록에 slice가 없다: %s" % missing)



# 작업 5의 때의 이 저장소의 옛 일지다 (Plan 03의 작업 5).
OLD_JOURNALS = ["docs/journal/2026-11-20.md", "docs/journal/2026-11-21.md", "docs/journal/2026-11-23.md", "docs/journal/2026-12-08.md"]


class ThisRepository(unittest.TestCase):
    def test_ac31_10_claude_md_names_the_new_path(self):
        body = text(ROOT / "CLAUDE.md")
        self.assertIn(NEW_PATH, body, "AC-31.10: 이 저장소의 CLAUDE.md가 새 일지의 경로를 적어야 한다")
        self.assertNotIn(OLD_PATH, body, "AC-31.10: 이 저장소의 CLAUDE.md에 옛 경로가 남아 있다")

    def test_ac33_3_old_journals_keep_their_names(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--", "docs/journal"], cwd=str(ROOT), capture_output=True, text=True,
        ).stdout.split()
        missing = [name for name in OLD_JOURNALS if name not in tracked or not (ROOT / name).is_file()]
        self.assertEqual([], missing, "AC-33.3: 옛 일지의 이름이 바뀌었거나 없다: %s" % missing)
        old_shape = sorted(n for n in tracked if re.fullmatch(r"docs/journal/[0-9]{4}-[0-9]{2}-[0-9]{2}\.md", n))
        self.assertEqual(OLD_JOURNALS, old_shape, "AC-33.3: 옛 일지는 작업 5의 때의 %d개뿐이다. 새 일지를 옛 이름으로 쓰지 않는다: %s" % (len(OLD_JOURNALS), old_shape))


if __name__ == "__main__":
    unittest.main()
