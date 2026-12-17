"""슬라이스의 식별자를 브레인스토밍의 번호로 짓는다. Spec 04의 AC-41.1 ~ AC-41.5, AC-42.1 ~ AC-42.7, AC-43.1, AC-44.1, AC-44.2, AC-45.1. ADR-0007의 규칙 1 ~ 5.

AC-41 ~ AC-44는 스킬의 글의 요구다 (Spec 04의 "받아들인 한계" 4번). 글에 그 문장이 있는지 본다. 모델의 행동은 보지 않는다 (ADR-0007의 규칙 5).
ADR-0007의 규칙 1은 `tstack-check.py`의 `slice`와 `journal`을 임시의 git 저장소에서 돌린다.
"""
import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

ROOT = support.ROOT
T_MODE = ROOT / "plugins" / "tstack" / "skills" / "t-mode"
CHECK = T_MODE / "scripts" / "tstack-check.py"
FORMAT = T_MODE / "references" / "journal-format.md"
TEMPLATES = T_MODE / "references" / "doc-templates.md"
KICKOFF = T_MODE / "playbooks" / "kickoff.md"
DESIGN = T_MODE / "playbooks" / "design-docs.md"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
DAY = "2026-12-09"
WITH_TICKET = "04-reco-440-onnx-version"
WITHOUT_TICKET = "04-slice-number-rule"

PROPOSE = "브레인스토밍을 쓰기 전에 사용자에게 식별자를 제안한다"
WRITE_BRAINSTORMING = "`docs/brainstorming/<슬라이스의 식별자>.md`를 쓴다"
NEXT_NUMBER = "작업 트리의 `docs/brainstorming/`의 파일 이름의 앞의 번호 중 가장 큰 수에 1을 더한 것이다"


def text(path):
    return path.read_text(encoding="utf-8")


def template_row(name):
    return next((l for l in text(TEMPLATES).splitlines() if l.startswith("| %s |" % name)), "")


class SkillText(unittest.TestCase):
    def says(self, id_, path, *phrases):
        body = text(path)
        missing = [p for p in phrases if p not in body]
        self.assertEqual([], missing, "%s: %s에 이 문장이 없다: %s" % (id_, path.relative_to(ROOT), missing))

    def row_says(self, id_, name, path):
        row = template_row(name)
        self.says(id_, TEMPLATES, "| %s |" % name)
        self.assertIn(path, row, "%s: 문서의 틀의 '%s'의 위치가 %s가 아니다: %s" % (id_, name, path, row))

    # 목표 41
    def test_ac41_1_identifier_is_number_ticket_keyword(self):
        self.says("AC-41.1", FORMAT, "모양: `<브레인스토밍의 번호>-<티켓>-<키워드>`")

    def test_ac41_2_without_a_ticket_is_number_keyword(self):
        self.says("AC-41.2", FORMAT, "티켓이 없는 프로젝트: `<브레인스토밍의 번호>-<키워드>`")

    def test_ac41_3_ticket_is_lowercase(self):
        self.says("AC-41.3", FORMAT, "티켓은 소문자로 쓴다")

    def test_ac41_4_keyword_has_one_or_two_words(self):
        self.says("AC-41.4", FORMAT, "키워드는 1 ~ 2개의 낱말로 짓는 것을 권장한다", "이 규칙의 앞에 지은 식별자는 예외다")

    def test_ac41_5_ticket_underscore_becomes_dash(self):
        self.says("AC-41.5", FORMAT, "티켓의 `_`는 `-`로 바꾼다")

    # 목표 42
    def test_ac42_1_kickoff_writes_brainstorming_by_identifier(self):
        self.says("AC-42.1", KICKOFF, WRITE_BRAINSTORMING)

    def test_ac42_2_kickoff_takes_the_next_number(self):
        self.says("AC-42.2", KICKOFF, "브레인스토밍의 번호는 " + NEXT_NUMBER)

    def test_ac42_3_spec_file_is_the_identifier(self):
        self.row_says("AC-42.3", "spec", "`docs/spec/<슬라이스의 식별자>.md`")

    def test_ac42_4_plan_file_is_the_identifier(self):
        self.row_says("AC-42.4", "plan", "`docs/plan/<슬라이스의 식별자>.md`")

    def test_ac42_5_brainstorming_file_is_the_identifier(self):
        self.row_says("AC-42.5", "브레인스토밍", "`docs/brainstorming/<슬라이스의 식별자>.md`")

    def test_ac42_6_kickoff_proposes_the_identifier_before_writing(self):
        self.says("AC-42.6", KICKOFF, PROPOSE, "사용자가 식별자를 정한다", WRITE_BRAINSTORMING)
        body = text(KICKOFF)
        self.assertLess(
            body.index(PROPOSE), body.index(WRITE_BRAINSTORMING),
            "AC-42.6: 킥오프의 playbook에서 식별자의 제안이 브레인스토밍을 쓰는 단계보다 앞이어야 한다",
        )

    def test_ac42_7_steps_before_the_identifier_go_to_the_first_journal(self):
        self.says("AC-42.7", FORMAT, "식별자가 정해지기 전의 스텝은 식별자가 정해진 뒤의 첫 일지에 스텝 1로 적는다")

    # 목표 43
    def test_ac43_1_design_docs_sends_to_kickoff_without_brainstorming(self):
        self.says("AC-43.1", DESIGN, "슬라이스의 브레인스토밍이 없으면 킥오프(`kickoff.md`)를 먼저 한다")

    # 목표 44
    def test_ac44_1_rename_all_slice_documents(self):
        self.says(
            "AC-44.1", FORMAT,
            "식별자가 바뀌면 슬라이스의 문서(브레인스토밍, spec, plan, 새 일지)의 이름을 모두 새 식별자로 바꾼다",
        )

    def test_ac44_2_renaming_a_journal_keeps_its_steps(self):
        self.says("AC-44.2", FORMAT, "새 일지의 이름을 바꿀 때 스텝의 내용은 바꾸지 않는다")

    # ADR-0007
    def test_adr0007_2_identifier_is_the_brainstorming_file_name(self):
        self.says(
            "ADR-0007 규칙 2", FORMAT,
            "슬라이스의 식별자는 슬라이스의 브레인스토밍의 파일 이름에서 `.md`를 뺀 것이다",
        )

    def test_adr0007_3_number_is_the_largest_plus_one_or_01(self):
        self.says("ADR-0007 규칙 3", KICKOFF, NEXT_NUMBER, "파일이 없으면 `01`이다", "번호는 글자의 순서가 아니고 숫자로 비교한다")

    def test_adr0007_4_ticket_examples(self):
        self.says("ADR-0007 규칙 4", FORMAT, "`RECO-440` → `reco-440`", "`DATA_ENG-12` → `data-eng-12`")


class TextTestsUseFixedPhrases(unittest.TestCase):
    def test_adr0007_5_text_requirement_tests_look_for_phrases(self):
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        text_tests = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name.startswith(("test_ac41_", "test_ac42_", "test_ac43_", "test_ac44_"))
        ]
        self.assertEqual(15, len(text_tests), "ADR-0007 규칙 5: 스킬의 글의 요구(AC-41.1 ~ AC-44.2)의 테스트는 15개다")
        without = [
            node.name for node in text_tests
            if not any(
                isinstance(call, ast.Call) and getattr(call.func, "attr", "") in ("says", "row_says")
                for call in ast.walk(node)
            )
        ]
        self.assertEqual([], without, "ADR-0007 규칙 5: 고정된 문장을 찾지 않는 테스트가 있다")


def git(repo, *args):
    done = subprocess.run(GIT + list(args), cwd=str(repo), capture_output=True, text=True)
    assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stderr)


def check(repo, *args):
    done = subprocess.run([sys.executable, str(CHECK)] + list(args), cwd=str(repo), capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


def repo_with_journal(tmp, slice_id):
    """브레인스토밍이 없는 저장소다. 브랜치 work에 오늘의 그 슬라이스의 새 일지만 있다."""
    repo = Path(tmp) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("root\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "main")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(repo, "checkout", "-q", "-b", "work")
    journal = repo / "docs" / "journal" / ("%s-%s.md" % (DAY, slice_id))
    journal.parent.mkdir(parents=True)
    journal.write_text("# 일지\n", encoding="utf-8")
    return repo


class CheckSeesOnlyTheShape(unittest.TestCase):
    def test_adr0007_1_slice_and_journal_take_both_shapes(self):
        for slice_id in (WITH_TICKET, WITHOUT_TICKET):
            with self.subTest(slice_id), tempfile.TemporaryDirectory() as tmp:
                repo = repo_with_journal(tmp, slice_id)
                self.assertEqual(
                    (0, slice_id), check(repo, "slice"),
                    "ADR-0007 규칙 1: slice가 %s를 찾아야 한다. 브레인스토밍이 없어도 찾는다" % slice_id,
                )
                code, out = check(repo, "journal", "--date", DAY, "--slice", slice_id)
                self.assertEqual(0, code, "ADR-0007 규칙 1: journal이 --slice %s를 받아야 한다: %s" % (slice_id, out))

    def test_ac64_6_number_after_99_is_read(self):
        for slice_id in ("99-last", "100-next", "1000-reco-440-far", "12345-x"):
            with self.subTest(slice_id), tempfile.TemporaryDirectory() as tmp:
                repo = repo_with_journal(tmp, slice_id)
                self.assertEqual((0, slice_id), check(repo, "slice"), "AC-64.6: slice가 %s를 찾아야 한다" % slice_id)
                code, out = check(repo, "journal", "--date", DAY, "--slice", slice_id)
                self.assertEqual(0, code, "AC-64.6: journal이 --slice %s를 받아야 한다: %s" % (slice_id, out))

    def test_ac64_6_one_digit_padded_and_date_are_not_numbers(self):
        for slice_id in ("3-short", "006-padded", "0100-padded", "2026-12-17", "2026-12-17-06-mine"):
            with self.subTest(slice_id), tempfile.TemporaryDirectory() as tmp:
                repo = repo_with_journal(tmp, slice_id)
                self.assertEqual(2, check(repo, "slice")[0], "AC-64.6: %s는 식별자가 아니다" % slice_id)
                self.assertEqual(
                    2, check(repo, "journal", "--date", DAY, "--slice", slice_id)[0],
                    "AC-64.6: journal이 %s를 미확정으로 끝내야 한다" % slice_id,
                )


RELEASE_040 = "tstack--v0.4.0"
MANIFEST = "plugins/tstack/.claude-plugin/plugin.json"


class Release040(unittest.TestCase):
    def test_ac45_1_release_tag_has_tstack_version_0_4_0(self):
        """태그가 있으면 태그의 매니페스트를 본다. 태그의 앞(릴리스의 커밋의 CI)에는 태그로 만들 작업 트리의 매니페스트를 본다."""
        tagged = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", "refs/tags/%s" % RELEASE_040],
            cwd=str(ROOT), capture_output=True, text=True,
        ).returncode == 0
        if tagged:
            shown = subprocess.run(
                ["git", "show", "%s:%s" % (RELEASE_040, MANIFEST)], cwd=str(ROOT), capture_output=True, text=True,
            )
            self.assertEqual(0, shown.returncode, "AC-45.1: %s의 매니페스트를 읽지 못했다: %s" % (RELEASE_040, shown.stderr))
            version, where = json.loads(shown.stdout).get("version"), "릴리스의 태그 %s" % RELEASE_040
        else:
            version, where = json.loads((ROOT / MANIFEST).read_text(encoding="utf-8")).get("version"), "태그가 없다. 작업 트리"
        self.assertEqual("0.4.0", version, "AC-45.1: %s의 tstack의 플러그인 매니페스트의 version은 0.4.0이어야 한다" % where)


if __name__ == "__main__":
    unittest.main()
