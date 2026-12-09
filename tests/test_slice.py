"""`tstack-check.py slice`를 검사한다. ADR-0005의 규칙 1, 3 ~ 7, 11. Spec 03의 AC-31.6, AC-31.7의 바탕.

테스트는 임시의 git 저장소에서 상태를 만든다. 원격은 없다. `refs/remotes/origin/HEAD`를 직접 만들어서 기본 가지를 정한다.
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
CHECK = ROOT / "plugins" / "tstack" / "skills" / "t-mode" / "scripts" / "tstack-check.py"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
UNDECIDED = 2


def git(repo, *args):
    done = subprocess.run(GIT + list(args), cwd=str(repo), capture_output=True, text=True)
    assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stderr)
    return done.stdout.strip()


def write(repo, rel, text="# 일지\n"):
    path = Path(repo) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def new_repo(tmp, on_main=()):
    """기본 가지 main에 일지 on_main을 커밋하고, origin/HEAD를 main에 둔다. 그 뒤에 브랜치 work로 간다."""
    repo = Path(tmp) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo, "README.md", "root\n")
    for rel in on_main:
        write(repo, rel)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "main")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(repo, "checkout", "-q", "-b", "work")
    return repo


def commit(repo, *rels):
    for rel in rels:
        write(repo, rel)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "work")


def slice_of(repo):
    done = subprocess.run([sys.executable, str(CHECK), "slice"], cwd=str(repo), capture_output=True, text=True)
    return done.returncode, done.stdout.strip()


class SliceCommand(unittest.TestCase):
    def test_adr0005_3_slice_command_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            commit(repo, "docs/journal/2026-12-08-03-journal-by-slice.md")
            done = subprocess.run([sys.executable, str(CHECK), "slice"], cwd=str(repo), capture_output=True, text=True)
        self.assertNotIn("invalid choice", done.stderr, "ADR-0005 규칙 3: tstack-check.py에 slice 명령이 없다")
        self.assertEqual(0, done.returncode, "ADR-0005 규칙 3: slice 명령이 돌아야 한다: %s %s" % (done.stdout, done.stderr))

    def test_adr0005_6_one_slice_prints_the_identifier_and_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            commit(repo, "docs/journal/2026-12-08-03-journal-by-slice.md", "docs/journal/2026-12-09-03-journal-by-slice.md")
            result = slice_of(repo)
        self.assertEqual((0, "03-journal-by-slice"), result, "ADR-0005 규칙 6: 식별자 1개를 한 줄로 출력하고 통과해야 한다")

    def test_adr0005_4_uncommitted_new_journal_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            write(repo, "docs/journal/2026-12-08-03-journal-by-slice.md")
            result = slice_of(repo)
        self.assertEqual((0, "03-journal-by-slice"), result, "ADR-0005 규칙 4: 커밋하지 않은 새 일지도 브랜치의 일지다")

    def test_adr0005_4_journals_of_the_default_branch_do_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp, on_main=["docs/journal/2026-12-01-02-trealworld-cleanup.md"])
            commit(repo, "docs/journal/2026-12-08-03-journal-by-slice.md")
            result = slice_of(repo)
        self.assertEqual((0, "03-journal-by-slice"), result, "ADR-0005 규칙 4: 기본 가지의 일지는 세지 않는다")

    def test_adr0005_4_old_journals_do_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            commit(repo, "docs/journal/2026-12-08.md")
            code, out = slice_of(repo)
        self.assertEqual(UNDECIDED, code, "ADR-0005 규칙 4: 옛 일지는 세지 않는다. 0개이면 미확정이다: %s" % out)
        self.assertIn("0개", out, "ADR-0005 규칙 4: 미확정의 이유가 '슬라이스 0개'여야 한다: %s" % out)

    def test_adr0005_7_no_slice_is_undecided(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            code, out = slice_of(repo)
        self.assertEqual(UNDECIDED, code, "ADR-0005 규칙 7: 식별자가 0개이면 미확정이다: %s" % out)
        self.assertIn("0개", out, "ADR-0005 규칙 7: 출력이 찾은 수를 말해야 한다: %s" % out)

    def test_adr0005_7_two_slices_are_undecided_and_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            commit(repo, "docs/journal/2026-12-08-03-journal-by-slice.md")
            write(repo, "docs/journal/2026-12-08-04-other.md")
            code, out = slice_of(repo)
        self.assertEqual(UNDECIDED, code, "ADR-0005 규칙 7: 식별자가 2개이면 미확정이다: %s" % out)
        self.assertIn("03-journal-by-slice", out, "ADR-0005 규칙 7: 찾은 식별자를 모두 출력해야 한다: %s" % out)
        self.assertIn("04-other", out, "ADR-0005 규칙 7: 찾은 식별자를 모두 출력해야 한다: %s" % out)

    def test_adr0005_5_without_origin_head_is_undecided(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            commit(repo, "docs/journal/2026-12-08-03-journal-by-slice.md")
            git(repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
            code, out = slice_of(repo)
        self.assertEqual(UNDECIDED, code, "ADR-0005 규칙 5: origin/HEAD가 없으면 미확정이다: %s" % out)
        self.assertIn("origin/HEAD", out, "ADR-0005 규칙 5: 출력이 이유(origin/HEAD)를 말해야 한다: %s" % out)

    def test_adr0005_1_names_outside_the_identifier_shape_are_not_slices(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = new_repo(tmp)
            commit(
                repo,
                "docs/journal/2026-12-08-03-journal-by-slice.md",
                "docs/journal/2026-12-08-3-short.md",
                "docs/journal/2026-12-08-04-Upper.md",
                "docs/journal/2026-12-08-05-under_score.md",
                "docs/journal/2026-12-08-06-trailing-.md",
            )
            result = slice_of(repo)
        self.assertEqual((0, "03-journal-by-slice"), result, "ADR-0005 규칙 1: 식별자의 모양이 아닌 이름은 슬라이스가 아니다")

    def test_adr0005_11_slice_uses_only_the_standard_library_and_git(self):
        tree = ast.parse(CHECK.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                imports.add(node.module.split(".")[0])
        outside = sorted(name for name in imports if not support._is_stdlib(name))
        self.assertEqual([], outside, "ADR-0005 규칙 11: tstack-check.py는 표준 라이브러리만 import한다")
        programs = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "run" and node.args:
                first = node.args[0]
                if isinstance(first, ast.List) and first.elts and isinstance(first.elts[0], ast.Constant):
                    programs.add(first.elts[0].value)
        self.assertEqual({"git"}, programs, "ADR-0005 규칙 11: 바깥의 프로그램은 git만 부른다")


RELEASE_030 = "tstack--v0.3.0"


class Release030(unittest.TestCase):
    def test_ac35_1_release_tag_has_tstack_version_0_3_0(self):
        released = json.loads(git(ROOT, "show", "%s:plugins/tstack/.claude-plugin/plugin.json" % RELEASE_030))
        self.assertEqual(
            "0.3.0", released.get("version"),
            "AC-35.1: 릴리스의 태그 %s의 tstack의 플러그인 매니페스트의 version은 0.3.0이어야 한다" % RELEASE_030,
        )

    def test_ac35_2_explain_diff_is_the_same_as_its_last_release(self):
        changed = git(ROOT, "diff", "--name-only", "explain-diff--v0.1.1", "--", "plugins/explain-diff")
        untracked = git(ROOT, "ls-files", "--others", "--exclude-standard", "--", "plugins/explain-diff")
        self.assertEqual(
            "", (changed + untracked).strip(),
            "AC-35.2: explain-diff의 폴더가 explain-diff--v0.1.1과 달라졌다: %s" % (changed + untracked),
        )


if __name__ == "__main__":
    unittest.main()
