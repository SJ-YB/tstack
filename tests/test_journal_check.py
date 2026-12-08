"""`tstack-check.py journal --slice`를 검사한다. Spec 03의 AC-32.1 ~ AC-32.6. ADR-0005의 규칙 2, 8, 9.

테스트는 임시의 git 저장소에서 상태를 만든다. 날짜는 `--date`로 고정한다.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

ROOT = support.ROOT
CHECK = ROOT / "plugins" / "tstack" / "skills" / "t-mode" / "scripts" / "tstack-check.py"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
PASS, FAIL, UNDECIDED = 0, 1, 2
DAY = "2026-12-09"
SLICE = "03-journal-by-slice"
MINE = "docs/journal/%s-%s.md" % (DAY, SLICE)


def git(repo, *args):
    done = subprocess.run(GIT + list(args), cwd=str(repo), capture_output=True, text=True)
    assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stderr)


def write(repo, rel, text="# 일지\n"):
    path = Path(repo) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def new_repo(tmp):
    repo = Path(tmp) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo, "README.md", "root\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "first")
    return repo


def journal(repo, *args):
    done = subprocess.run(
        [sys.executable, str(CHECK), "journal", "--date", DAY] + list(args),
        cwd=str(repo), capture_output=True, text=True,
    )
    return done.returncode, done.stdout + done.stderr


class JournalBySlice(unittest.TestCase):
    def test_ac32_1_journal_takes_the_slice_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            write(repo, "src.txt", "change\n")
            write(repo, MINE)
            code, out = journal(repo, "--slice", SLICE)
        self.assertNotIn("unrecognized arguments", out, "AC-32.1: journal이 --slice를 받지 않는다")
        self.assertEqual(PASS, code, "AC-32.1: --slice의 일지가 바뀌었으면 통과다: %s" % out)

    def test_ac32_2_changed_slice_journal_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            write(repo, "src.txt", "change\n")
            write(repo, MINE)
            code, out = journal(repo, "--slice", SLICE)
        self.assertEqual(PASS, code, "AC-32.2: 오늘의 그 슬라이스의 새 일지가 바뀌었으면 통과해야 한다: %s" % out)
        self.assertIn(MINE, out, "AC-32.2: 출력이 본 일지의 경로를 말해야 한다: %s" % out)

    def test_ac32_3_missing_slice_journal_fails(self):
        cases = {
            "일지가 없다": [],
            "다른 슬라이스의 새 일지만": ["docs/journal/%s-04-other.md" % DAY],
            "옛 일지만": ["docs/journal/%s.md" % DAY],
        }
        for name, journals in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                repo = new_repo(tmp)
                write(repo, "src.txt", "change\n")
                for rel in journals:
                    write(repo, rel)
                code, out = journal(repo, "--slice", SLICE)
                self.assertEqual(FAIL, code, "AC-32.3: %s이면 실패해야 한다: %s" % (name, out))
                self.assertIn(MINE, out, "AC-32.3: 실패의 글이 찾은 일지의 경로를 말해야 한다: %s" % out)

    def test_ac32_4_without_slice_is_undecided(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            write(repo, "src.txt", "change\n")
            write(repo, "docs/journal/%s.md" % DAY)
            code, out = journal(repo)
        self.assertEqual(UNDECIDED, code, "AC-32.4: --slice가 없으면 미확정이다: %s" % out)
        self.assertIn("--slice", out, "AC-32.4: 미확정의 이유가 --slice여야 한다: %s" % out)

    def test_ac32_5_bad_slice_is_undecided(self):
        for bad in ("3-x", "03", "03-Upper", "03-under_score", "03-x-", "../03-x"):
            with self.subTest(bad), tempfile.TemporaryDirectory() as tmp:
                repo = new_repo(tmp)
                write(repo, "src.txt", "change\n")
                code, out = journal(repo, "--slice", bad)
                self.assertEqual(UNDECIDED, code, "AC-32.5: --slice %s는 식별자의 모양이 아니다. 미확정이다: %s" % (bad, out))
                self.assertIn("식별자", out, "AC-32.5: 미확정의 이유가 식별자의 모양이어야 한다: %s" % out)

    def test_adr0005_8_slice_value_is_checked_with_rule_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            write(repo, "src.txt", "change\n")
            write(repo, "docs/journal/%s-03-Bad.md" % DAY)
            code, out = journal(repo, "--slice", "03-Bad")
        self.assertEqual(UNDECIDED, code, "ADR-0005 규칙 8: 규칙 1에 맞지 않는 --slice는 일지가 있어도 미확정이다: %s" % out)
        self.assertIn("식별자", out, "ADR-0005 규칙 8: 미확정의 이유가 식별자의 모양이어야 한다: %s" % out)

    def test_ac32_6_clean_tree_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            code, out = journal(repo, "--slice", SLICE)
        self.assertEqual(PASS, code, "AC-32.6: 바뀐 파일이 없으면 통과해야 한다: %s" % out)

    def test_adr0005_2_file_name_is_date_dash_slice(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            write(repo, "src.txt", "change\n")
            write(repo, "docs/journal/%s/%s.md" % (SLICE, DAY))
            write(repo, "docs/journal/%s_%s.md" % (DAY, SLICE))
            code, out = journal(repo, "--slice", SLICE)
        self.assertEqual(FAIL, code, "ADR-0005 규칙 2: 일지의 이름은 <날짜>-<식별자>.md뿐이다: %s" % out)

    def test_adr0005_9_only_that_journal_counts(self):
        cases = {
            "식별자가 더 긴 다른 슬라이스": "docs/journal/%s-%s-extra.md" % (DAY, SLICE),
            "같은 슬라이스의 다른 날": "docs/journal/2026-12-08-%s.md" % SLICE,
        }
        for name, rel in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                repo = new_repo(tmp)
                write(repo, "src.txt", "change\n")
                write(repo, rel)
                code, out = journal(repo, "--slice", SLICE)
                self.assertEqual(FAIL, code, "ADR-0005 규칙 9: %s의 일지는 그 일지를 대신하지 않는다: %s" % (name, out))


if __name__ == "__main__":
    unittest.main()
