"""문서가 다른 git 저장소에 있을 때의 `tstack-check.py`를 검사한다. Spec 05, ADR-0008.

테스트는 임시의 저장소 둘을 만든다: 코드 저장소 `app`과 문서 저장소 `notes`.
`app/docs/<폴더>`는 `notes/app/<폴더>`로 가는 심볼릭 링크다.
"""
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
PASS, FAIL, UNDECIDED = 0, 1, 2
DAY = "2026-12-15"
S, OTHER = "05-mine", "06-other"
MINE = "docs/journal/%s-%s.md" % (DAY, S)
OTHERS = "docs/journal/%s-%s.md" % (DAY, OTHER)
FOLDERS = ("journal", "spec", "domain", "plan")


def git(repo, *args):
    done = subprocess.run(GIT + list(args), cwd=str(repo), capture_output=True, text=True)
    assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stderr)
    return done.stdout.strip()


def write(root, rel, text="# 글\n"):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def code_repo(tmp):
    """기본 가지 main과 origin/HEAD가 있고, 지금의 브랜치가 work인 코드 저장소."""
    app = Path(tmp) / "app"
    app.mkdir()
    git(app, "init", "-q", "-b", "main")
    write(app, "src.txt", "first\n")
    git(app, "add", ".")
    git(app, "commit", "-q", "-m", "first")
    git(app, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(app, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(app, "checkout", "-q", "-b", "work")
    return app


def linked(tmp):
    """코드 저장소와 문서 저장소를 만들고 링크로 잇는다. (app, notes)를 준다."""
    app = code_repo(tmp)
    notes = Path(tmp) / "notes"
    notes.mkdir()
    git(notes, "init", "-q", "-b", "main")
    write(notes, "README.md", "notes\n")
    git(notes, "add", ".")
    git(notes, "commit", "-q", "-m", "first")
    (app / "docs").mkdir()
    exclude = app / ".git" / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    with exclude.open("a", encoding="utf-8") as out:
        for folder in FOLDERS:
            (notes / "app" / folder).mkdir(parents=True)
            (app / "docs" / folder).symlink_to(notes / "app" / folder)
            out.write("/docs/%s\n" % folder)
    assert git(app, "status", "--porcelain") == ""
    return app, notes


def save(notes):
    git(notes, "add", ".")
    git(notes, "commit", "-q", "-m", "docs")


def run(app, *args):
    done = subprocess.run([sys.executable, str(CHECK)] + list(args), cwd=str(app), capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def journal(app):
    return run(app, "journal", "--date", DAY, "--slice", S)


def head(branch):
    return "# 작업 일지\n\n브랜치: %s\n\n## 스텝 1\n" % branch


class Temp(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name


class Journal(Temp):
    def test_ac51_1_changed_journal_in_the_docs_repository_passes(self):
        app, _ = linked(self.tmp)
        write(app, "src.txt", "change\n")
        write(app, MINE)
        code, out = journal(app)
        self.assertEqual(PASS, code, "AC-51.1: 문서 저장소의 그 일지가 바뀌었으면 통과해야 한다: %s" % out)
        self.assertIn(MINE, out, "AC-51.1: 출력이 본 일지의 경로를 말해야 한다: %s" % out)

    def test_ac51_1_changed_tracked_journal_passes(self):
        app, notes = linked(self.tmp)
        write(app, MINE)
        save(notes)
        write(app, "src.txt", "change\n")
        write(app, MINE, "# 글\n\n## 스텝 2\n")
        code, out = journal(app)
        self.assertEqual(PASS, code, "AC-51.1: 커밋한 일지에 스텝을 더했으면 통과해야 한다: %s" % out)

    def test_ac51_2_code_without_journal_fails(self):
        app, notes = linked(self.tmp)
        write(app, MINE)
        save(notes)
        write(app, "src.txt", "change\n")
        code, out = journal(app)
        self.assertEqual(FAIL, code, "AC-51.2: 코드만 바뀌었으면 실패해야 한다: %s" % out)
        self.assertIn(MINE, out, "AC-51.2: 실패의 글이 찾은 일지의 경로를 말해야 한다: %s" % out)

    def test_ac51_3_other_slice_documents_do_not_count(self):
        app, _ = linked(self.tmp)
        write(app, OTHERS)
        write(app, "docs/spec/%s.md" % OTHER)
        code, out = journal(app)
        self.assertEqual(PASS, code, "AC-51.3: 다른 슬라이스의 문서는 이 세션의 변경이 아니다: %s" % out)

    def test_ac51_3_other_projects_in_the_docs_repository_do_not_count(self):
        app, notes = linked(self.tmp)
        write(notes, "another/spec/%s.md" % S)
        code, out = journal(app)
        self.assertEqual(PASS, code, "AC-51.3: 다른 코드 저장소의 문서는 세지 않는다: %s" % out)

    def test_ac51_3_file_at_the_root_of_the_docs_repository_does_not_count(self):
        app = code_repo(self.tmp)
        notes = Path(self.tmp) / "notes"
        (notes / "journal").mkdir(parents=True)
        git(notes, "init", "-q", "-b", "main")
        (app / "docs").mkdir()
        (app / "docs" / "journal").symlink_to(notes / "journal")
        (app / ".git" / "info").mkdir(exist_ok=True)
        (app / ".git" / "info" / "exclude").write_text("/docs/journal\n", encoding="utf-8")
        write(notes, "README.md")
        code, out = journal(app)
        self.assertEqual(PASS, code, "AC-51.3: 문서 저장소의 뿌리의 파일은 세지 않는다: %s" % out)

    def test_ac51_3_longer_identifier_is_another_slice(self):
        app, _ = linked(self.tmp)
        write(app, "docs/spec/%s-extra.md" % S)
        code, out = journal(app)
        self.assertEqual(PASS, code, "AC-51.3: 식별자가 더 긴 슬라이스의 문서는 세지 않는다: %s" % out)

    def test_ac51_4_own_spec_without_journal_fails(self):
        app, _ = linked(self.tmp)
        write(app, "docs/spec/%s.md" % S)
        code, out = journal(app)
        self.assertEqual(FAIL, code, "AC-51.4: 이 슬라이스의 spec만 바뀌어도 일지가 있어야 한다: %s" % out)
        self.assertIn(MINE, out, "AC-51.4: 실패의 글이 찾은 일지의 경로를 말해야 한다: %s" % out)


class Slice(Temp):
    def test_ac52_1_branch_line_finds_the_slice(self):
        app, notes = linked(self.tmp)
        write(app, MINE, head("work"))
        write(app, "docs/journal/2026-12-14-%s.md" % S, head("work"))
        write(app, OTHERS, head("else"))
        save(notes)
        code, out = run(app, "slice")
        self.assertEqual((PASS, S), (code, out.strip()), "AC-52.1: 브랜치의 줄이 지금의 브랜치인 슬라이스를 찾아야 한다")

    def test_ac52_1_branch_line_with_backticks_is_the_same(self):
        app, _ = linked(self.tmp)
        write(app, MINE, head("`work`"))
        code, out = run(app, "slice")
        self.assertEqual((PASS, S), (code, out.strip()), "AC-52.1: 코드의 표시가 있는 이름도 같은 이름이다")

    def test_ac52_1_branch_line_after_the_first_step_does_not_count(self):
        app, _ = linked(self.tmp)
        write(app, MINE, "# 작업 일지\n\n## 스텝 1\n\n브랜치: work\n")
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "AC-52.1: 브랜치의 줄은 첫 스텝의 앞에 있어야 한다: %s" % out)
        self.assertIn("0개", out, "AC-52.1: 미확정의 이유가 '0개'여야 한다: %s" % out)

    def test_ac52_2_no_match_and_two_matches_are_undecided(self):
        app, _ = linked(self.tmp)
        write(app, MINE, head("else"))
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "AC-52.2: 0개이면 미확정이다: %s" % out)
        self.assertIn("work", out, "AC-52.2: 출력이 찾은 브랜치의 이름을 말해야 한다: %s" % out)
        write(app, MINE, head("work"))
        write(app, OTHERS, head("work"))
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "AC-52.2: 2개이면 미확정이다: %s" % out)
        for found in (S, OTHER):
            self.assertIn(found, out, "AC-52.2: 찾은 식별자를 모두 출력해야 한다: %s" % out)

    def test_ac52_3_default_branch_is_undecided(self):
        app, _ = linked(self.tmp)
        write(app, MINE, head("main"))
        git(app, "checkout", "-q", "main")
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "AC-52.3: 기본 가지에서는 미확정이다: %s" % out)
        self.assertIn("기본 가지", out, "AC-52.3: 미확정의 이유가 기본 가지여야 한다: %s" % out)

    def test_ac52_3_detached_head_is_undecided(self):
        app, _ = linked(self.tmp)
        write(app, MINE, head("work"))
        git(app, "checkout", "-q", "--detach")
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "AC-52.3: detached HEAD에서는 미확정이다: %s" % out)
        self.assertIn("detached", out, "AC-52.3: 미확정의 이유가 detached HEAD여야 한다: %s" % out)


def spec_text(*ids):
    return "".join("| %s | MUST | 글 |\n" % i for i in ids)


class Trace(Temp):
    def documents(self):
        """05-mine은 AC-5.1과 R1(domain 01), 06-other는 AC-6.1과 R1, R2(domain 02)를 가진다. 테스트는 05-mine의 것만 있다."""
        app = code_repo(self.tmp)
        write(app, "docs/spec/%s.md" % S, "[도메인](../domain/01-mine.md)\n" + spec_text("AC-5.1"))
        write(app, "docs/spec/%s.md" % OTHER, "[도메인](../domain/02-other.md)\n" + spec_text("AC-6.1"))
        write(app, "docs/domain/01-mine.md", spec_text("R1"))
        write(app, "docs/domain/02-other.md", spec_text("R1", "R2"))
        write(app, "docs/plan/%s.md" % S, "AC-5.1, R1\n")
        write(app, "docs/plan/%s.md" % OTHER, "AC-6.1, R1, R2\n")
        write(app, "tests/test_a.py", "def test_ac5_1_a(): pass\ndef test_r1_a(): pass\n")
        return app

    def trace(self, app, *args):
        return run(app, "trace", "--tests", "tests", *args)

    def test_ac53_1_other_slices_are_not_required(self):
        app = self.documents()
        code, out = self.trace(app, "--slice", S)
        self.assertEqual(PASS, code, "AC-53.1: 다른 슬라이스의 ID를 요구하지 않아야 한다: %s" % out)
        self.assertIn("수용 기준 1개, 규칙 1개", out, "AC-53.1: 그 슬라이스의 ID만 세야 한다: %s" % out)
        code, out = self.trace(app)
        self.assertEqual(FAIL, code, "AC-53.1: --slice가 없으면 지금처럼 모두 본다: %s" % out)

    def test_ac53_1_domain_linked_only_from_the_plan_counts(self):
        app = self.documents()
        write(app, "docs/spec/%s.md" % S, spec_text("AC-5.1"))
        write(app, "docs/plan/%s.md" % S, "[도메인](../domain/01-mine.md) AC-5.1, R1\n")
        code, out = self.trace(app, "--slice", S)
        self.assertEqual(PASS, code, "AC-53.1: plan만 링크한 domain도 그 슬라이스의 domain이다: %s" % out)
        self.assertIn("규칙 1개", out, "AC-53.1: plan이 링크한 domain의 규칙을 세야 한다: %s" % out)

    def test_ac53_2_missing_test_of_the_slice_is_found(self):
        app = self.documents()
        write(app, "tests/test_a.py", "def test_r1_a(): pass\n")
        code, out = self.trace(app, "--slice", S)
        self.assertEqual(FAIL, code, "AC-53.2: 그 슬라이스의 빠진 테스트를 찾아야 한다: %s" % out)
        self.assertIn("AC-5.1", out, "AC-53.2: 빠진 ID를 말해야 한다: %s" % out)
        self.assertNotIn("AC-6.1", out, "AC-53.1: 다른 슬라이스의 ID를 말하지 않아야 한다: %s" % out)

    def test_ac53_2_id_missing_in_the_plan_of_the_slice_is_found(self):
        app = self.documents()
        write(app, "docs/plan/%s.md" % S, "R1\n")
        write(app, "docs/plan/%s.md" % OTHER, "AC-5.1, AC-6.1, R1, R2\n")
        code, out = self.trace(app, "--slice", S)
        self.assertEqual(FAIL, code, "AC-53.2: 다른 슬라이스의 plan은 이 plan을 대신하지 않는다: %s" % out)
        self.assertIn("plan에 없다: AC-5.1", out, "AC-53.2: 이유가 plan이어야 한다: %s" % out)

    def test_ac53_2_missing_spec_is_undecided(self):
        app = self.documents()
        code, out = self.trace(app, "--slice", "07-none")
        self.assertEqual(UNDECIDED, code, "AC-53.2: 그 슬라이스의 spec이 없으면 미확정이다: %s" % out)
        self.assertIn("docs/spec/07-none.md", out, "AC-53.2: 없는 spec의 경로를 말해야 한다: %s" % out)

    def test_ac53_3_plan_may_name_an_id_of_another_spec(self):
        app = self.documents()
        write(app, "docs/plan/%s.md" % S, "AC-5.1, R1, AC-6.1, R2\n")
        code, out = self.trace(app, "--slice", S)
        self.assertEqual(PASS, code, "AC-53.3: 다른 문서가 정의한 ID는 문제가 아니다: %s" % out)
        write(app, "docs/plan/%s.md" % S, "AC-5.1, R1, AC-9.9\n")
        code, out = self.trace(app, "--slice", S)
        self.assertEqual(FAIL, code, "AC-53.3: 어디에도 없는 ID는 문제다: %s" % out)
        self.assertIn("AC-9.9", out, "AC-53.3: 없는 ID를 말해야 한다: %s" % out)


T_MODE = ROOT / "plugins" / "tstack" / "skills" / "t-mode"
FORMAT = T_MODE / "references" / "journal-format.md"
TRACE = "`scripts/tstack-check.py trace --slice <세션의 슬라이스>`"


class SkillText(unittest.TestCase):
    """스킬의 글의 요구다. 글에 그 문장이 있는지 본다. 모델의 행동은 보지 않는다."""

    def section(self):
        body = FORMAT.read_text(encoding="utf-8")
        title = "## 문서를 다른 저장소에 둘 때\n"
        self.assertIn(title, body, "AC-54: 일지의 형식에 문서 저장소의 절이 없다")
        return body.split(title, 1)[1].split("\n## ", 1)[0]

    def test_ac54_1_journal_head_names_the_branch(self):
        self.assertIn(
            "일지의 머리에 `브랜치: <브랜치의 이름>`을 적는다", self.section(),
            "AC-54.1: 일지의 형식이 브랜치의 줄을 적게 해야 한다",
        )

    def test_ac54_1_the_written_line_is_the_line_the_check_reads(self):
        """글이 보여 주는 예를 그대로 일지에 넣으면 `slice`가 찾는다."""
        example = next((l for l in self.section().splitlines() if l.startswith("브랜치: ")), "")
        self.assertTrue(example, "AC-54.1: 절에 브랜치의 줄의 예가 없다")
        with tempfile.TemporaryDirectory() as tmp:
            app, _ = linked(tmp)
            git(app, "checkout", "-q", "-b", example.split(": ", 1)[1])
            write(app, MINE, "# 작업 일지\n\n%s\n\n## 스텝 1\n" % example)
            code, out = run(app, "slice")
        self.assertEqual((PASS, S), (code, out.strip()), "AC-54.1: 예의 줄을 slice가 읽어야 한다")

    def test_ac54_2_wrap_up_reads_both_and_commits_code_first(self):
        body = (T_MODE / "playbooks" / "wrap-up.md").read_text(encoding="utf-8")
        for phrase in ("문서가 다른 저장소에 있으면 두 저장소의 상태를 읽는다", "코드를 먼저 커밋하고 문서를 나중에 커밋한다"):
            self.assertIn(phrase, body, "AC-54.2: 마무리의 playbook에 이 문장이 없다: %s" % phrase)

    def test_ac54_3_playbooks_run_trace_with_slice(self):
        for name in ("plan-task.md", "conformance.md", "status.md"):
            with self.subTest(name):
                body = (T_MODE / "playbooks" / name).read_text(encoding="utf-8")
                self.assertIn(TRACE, body, "AC-54.3: %s의 trace의 명령에 --slice가 없다" % name)
                self.assertNotIn("`scripts/tstack-check.py trace`", body, "AC-54.3: %s에 --slice가 없는 trace의 명령이 남아 있다" % name)

    def test_ac54_4_code_does_not_point_at_the_docs_repository(self):
        self.assertIn(
            "코드는 다른 저장소의 문서를 가리키지 않는다", self.section(),
            "AC-54.4: 일지의 형식이 코드에서 문서 저장소를 가리키지 않게 해야 한다",
        )


class SameRepository(Temp):
    def test_adr0008_1_link_inside_the_same_repository_is_not_another_repository(self):
        app = code_repo(self.tmp)
        (app / "notes" / "journal").mkdir(parents=True)
        (app / "docs").mkdir()
        (app / "docs" / "journal").symlink_to(app / "notes" / "journal")
        write(app, MINE, head("work"))
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "ADR-0008 규칙 1: 같은 저장소의 안의 링크는 문서 저장소가 아니다: %s" % out)

    def test_adr0008_1_linked_worktree_finds_the_docs_repository(self):
        app, notes = linked(self.tmp)
        tree = Path(self.tmp) / "tree"
        git(app, "worktree", "add", "-q", "-b", "side", str(tree))
        (tree / "docs").mkdir()
        (tree / "docs" / "journal").symlink_to(notes / "app" / "journal")
        write(tree, MINE, head("side"))
        code, out = run(tree, "slice")
        self.assertEqual((PASS, S), (code, out.strip()), "ADR-0008 규칙 1: worktree에서도 문서 저장소를 알아내야 한다")

    def test_adr0008_2_branch_line_is_ignored_without_a_docs_repository(self):
        app = code_repo(self.tmp)
        git(app, "checkout", "-q", "main")
        write(app, MINE, head("work"))
        git(app, "add", ".")
        git(app, "commit", "-q", "-m", "journal")
        git(app, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(app, "checkout", "-q", "-B", "work")
        code, out = run(app, "slice")
        self.assertEqual(UNDECIDED, code, "ADR-0008 규칙 2: 문서 저장소가 없으면 브랜치의 줄을 읽지 않는다: %s" % out)
        self.assertIn("0개", out, "ADR-0008 규칙 2: 미확정의 이유가 ADR-0005의 규칙 7이어야 한다: %s" % out)


RELEASE_050 = "tstack--v0.5.0"
MANIFEST = "plugins/tstack/.claude-plugin/plugin.json"


class Release050(unittest.TestCase):
    def test_ac55_1_release_tag_has_tstack_version_0_5_0(self):
        """태그가 있으면 태그의 매니페스트를 본다. 태그의 앞에는 태그로 만들 작업 트리의 매니페스트를 본다."""
        tagged = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", "refs/tags/%s" % RELEASE_050],
            cwd=str(ROOT), capture_output=True, text=True,
        ).returncode == 0
        if tagged:
            version, where = json.loads(git(ROOT, "show", "%s:%s" % (RELEASE_050, MANIFEST))).get("version"), "릴리스의 태그 %s" % RELEASE_050
        else:
            version, where = json.loads((ROOT / MANIFEST).read_text(encoding="utf-8")).get("version"), "태그가 없다. 작업 트리"
        self.assertEqual("0.5.0", version, "AC-55.1: %s의 tstack의 플러그인 매니페스트의 version은 0.5.0이어야 한다" % where)


if __name__ == "__main__":
    unittest.main()
