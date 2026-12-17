"""`tstack-check.py workspace`를 검사한다. Spec 06의 목표 61 ~ 63, ADR-0009.

테스트는 임시의 저장소를 만든다: 코드 저장소 `app`, 그 worktree `tree`, 문서 저장소 `store`.
사용자의 git의 설정은 읽지 않는다. `HOME`과 전역의 설정 파일이 임시의 폴더에 있다.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

CHECK = support.ROOT / "plugins" / "tstack" / "skills" / "t-mode" / "scripts" / "tstack-check.py"
PASS, FAIL, UNDECIDED = 0, 1, 2
KEY = "tstack.docsRepo"
FOLDERS = ("brainstorming", "spec", "domain", "adr", "plan", "journal", "review", "explain")


def write(root, rel, text="# 글\n"):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshot(*roots):
    """폴더의 모든 파일과 링크의 내용을 준다. `.git`의 안은 설정과 무시 규칙만 본다."""
    found = {}
    for root in roots:
        for folder, names, files in os.walk(str(root)):
            for name in names + files:
                path = Path(folder) / name
                if ".git" in path.parts and name not in ("config", "exclude"):
                    continue
                if path.is_symlink():
                    found[str(path)] = "-> " + os.readlink(str(path))
                else:
                    found[str(path)] = path.read_bytes() if path.is_file() else None
    return found


class Workspace(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(self.home), GIT_CONFIG_GLOBAL=str(self.home / ".gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"  # macOS의 Python은 캐시를 HOME에 만든다
        for key, value in (("user.name", "test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false")):
            self.git(self.tmp, "config", "--global", key, value)
        self.app = self.repo("app")
        self.store = self.repo("store")
        self.tree = self.tmp / "tree"
        self.git(self.app, "worktree", "add", "-q", "-b", "T-1", str(self.tree))

    def git(self, cwd, *args):
        done = subprocess.run(["git"] + list(args), cwd=str(cwd), env=self.env, capture_output=True, text=True)
        assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stderr)
        return done.stdout.strip()

    def repo(self, name):
        path = self.tmp / name
        path.mkdir()
        self.git(path, "init", "-q", "-b", "main")
        write(path, "README.md", name + "\n")
        self.git(path, "add", ".")
        self.git(path, "commit", "-q", "-m", "first")
        return path

    def setting(self, value, repo=None):
        where = ["-C", str(repo), "config"] if repo else ["config", "--global"]
        self.git(self.tmp, *(where + [KEY, str(value)]))

    def run_check(self, cwd, *args):
        done = subprocess.run([sys.executable, str(CHECK)] + list(args), cwd=str(cwd), env=self.env, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def workspace(self, cwd, *args):
        return self.run_check(cwd, "workspace", *args)

    def link_all(self, root):
        (Path(root) / "docs").mkdir(exist_ok=True)
        for folder in FOLDERS:
            (self.store / folder).mkdir(exist_ok=True)
            (Path(root) / "docs" / folder).symlink_to(self.store / folder)

    def status(self, repo):
        return self.git(repo, "status", "--porcelain", "--untracked-files=all")


class SettingOff(Workspace):
    def assert_off(self, id_, cwd, label):
        for args in ((), ("--docs-only",)):
            code, out = self.workspace(cwd, *args)
            self.assertEqual(PASS, code, "%s: %s: 통과해야 한다: %s" % (id_, label, out))
            self.assertIn("꺼졌다", out, "%s: 통과의 이유가 '꺼졌다'여야 한다: %s" % (id_, out))

    def test_ac61_1_no_setting_passes_everywhere(self):
        self.assert_off("AC-61.1", self.app, "설정이 없고 docs가 없는 원래의 작업 트리")
        write(self.app, "docs/spec/a.md")
        self.assert_off("AC-61.1", self.app, "설정이 없고 진짜 폴더가 있는 원래의 작업 트리")
        self.link_all(self.tree)
        self.assert_off("AC-61.1", self.tree, "설정이 없고 링크가 있는 worktree")

    def test_ac61_1_setting_that_points_at_this_repository_is_off(self):
        self.setting(self.app)
        self.assert_off("AC-61.1", self.app, "설정이 지금의 저장소")
        self.assert_off("AC-61.1", self.tree, "설정이 지금의 worktree의 저장소")

    def test_ac61_2_link_changes_nothing_when_off(self):
        write(self.app, "docs/spec/a.md")
        before = snapshot(self.app, self.tree, self.store, self.home)
        for cwd in (self.app, self.tree):
            code, out = self.workspace(cwd, "--link")
            self.assertEqual(PASS, code, "AC-61.2: 꺼졌으면 --link도 통과한다: %s" % out)
        self.assertEqual(before, snapshot(self.app, self.tree, self.store, self.home), "AC-61.2: 꺼졌으면 아무것도 바꾸지 않아야 한다")

    def test_ac61_3_git_settings_do_not_change(self):
        self.setting(self.store)
        configs = [self.home / ".gitconfig", self.app / ".git" / "config", self.store / ".git" / "config"]
        before = [c.read_bytes() for c in configs]
        self.workspace(self.tree, "--link")
        self.workspace(self.tree)
        self.assertEqual(before, [c.read_bytes() for c in configs], "AC-61.3: git의 설정을 바꾸지 않아야 한다")

    def test_ac61_4_repository_value_wins_over_the_global_value(self):
        other = self.repo("other")
        self.setting(self.store)
        self.setting(other, self.app)
        _, out = self.workspace(self.tree, "--link")
        self.assertIn(str(other), out, "AC-61.4: 코드 저장소의 값을 써야 한다: %s" % out)
        self.assertEqual(str(other / "spec"), os.path.realpath(str(self.tree / "docs" / "spec")), "AC-61.4: 링크가 코드 저장소의 값으로 가야 한다")

    def test_ac61_4_empty_repository_value_turns_it_off(self):
        self.setting(self.store)
        self.setting("", self.app)
        self.assert_off("AC-61.4", self.app, "코드 저장소의 값이 비었음")


class SettingOn(Workspace):
    def setUp(self):
        super().setUp()
        self.setting(self.store)

    def test_ac62_1_worktree_with_all_links_passes(self):
        self.link_all(self.tree)
        code, out = self.workspace(self.tree)
        self.assertEqual(PASS, code, "AC-62.1: worktree이고 링크가 맞으면 통과해야 한다: %s" % out)
        self.assertIn(str(self.store), out, "AC-62.1: 출력이 문서 저장소의 경로를 말해야 한다: %s" % out)

    def broken(self, id_, word, label):
        code, out = self.workspace(self.tree)
        self.assertEqual(FAIL, code, "%s: %s: 실패해야 한다: %s" % (id_, label, out))
        lines = [l for l in out.splitlines() if l.startswith("  - ")]
        self.assertEqual(1, len(lines), "%s: 문제는 하나여야 한다: %s" % (id_, out))
        self.assertIn("docs/spec", lines[0], "%s: 출력이 그 폴더를 말해야 한다: %s" % (id_, out))
        self.assertIn(word, lines[0], "%s: 출력이 이유를 말해야 한다: %s" % (id_, out))

    def test_ac62_2_each_reason_is_reported(self):
        self.link_all(self.tree)
        spec = self.tree / "docs" / "spec"
        spec.unlink()
        self.broken("AC-62.2", "없다", "링크가 없음")
        spec.mkdir()
        self.broken("AC-62.2", "진짜 폴더", "진짜 폴더")
        spec.rmdir()
        (self.store / "app" / "spec").mkdir(parents=True)
        spec.symlink_to(self.store / "app" / "spec")
        self.broken("AC-62.2", "다른 곳", "같은 저장소의 다른 폴더로 가는 링크")
        spec.unlink()
        spec.symlink_to(self.store / "adr")
        self.broken("AC-62.2", "다른 곳", "다른 종류의 폴더로 가는 링크")
        spec.unlink()
        spec.symlink_to(self.tmp / "gone")
        self.broken("AC-62.2", "다른 곳", "없는 곳으로 가는 링크")

    def test_ac62_2_missing_folder_in_the_docs_repository_is_reported(self):
        self.link_all(self.tree)
        (self.store / "spec").rmdir()
        self.broken("AC-62.2", "문서 저장소에 그 폴더가 없다", "문서 저장소에 폴더가 없음")

    def test_ac62_3_original_checkout_fails(self):
        self.link_all(self.app)
        code, out = self.workspace(self.app)
        self.assertEqual(FAIL, code, "AC-62.3: 원래의 작업 트리이면 실패해야 한다: %s" % out)
        self.assertIn("worktree", out, "AC-62.3: 실패의 이유가 worktree여야 한다: %s" % out)
        self.assertNotIn("docs/spec", out, "AC-62.3: 링크는 맞다. 링크를 말하지 않아야 한다: %s" % out)

    def test_ac62_4_docs_only_checks_only_links(self):
        self.link_all(self.app)
        code, out = self.workspace(self.app, "--docs-only")
        self.assertEqual(PASS, code, "AC-62.4: --docs-only는 worktree를 보지 않는다: %s" % out)
        (self.app / "docs" / "spec").unlink()
        code, out = self.workspace(self.app, "--docs-only")
        self.assertEqual(FAIL, code, "AC-62.4: --docs-only도 링크는 본다: %s" % out)
        self.assertIn("docs/spec", out, "AC-62.4: 이유가 링크여야 한다: %s" % out)

    def test_ac62_5_unusable_value_is_undecided(self):
        (self.store / "sub").mkdir()
        plain = self.tmp / "plain"
        plain.mkdir()
        for value in ("../store", "~nobody-here/x", self.tmp / "gone", plain, self.store / "sub"):
            with self.subTest(str(value)):
                self.setting(value)
                before = snapshot(self.tree, self.store)
                code, out = self.workspace(self.tree, "--link")
                self.assertEqual(UNDECIDED, code, "AC-62.5: 쓸 수 없는 값이면 미확정이다: %s" % out)
                self.assertIn("미확정: workspace", out, "AC-62.5: 명령의 미확정이어야 한다: %s" % out)
                self.assertIn(KEY, out, "AC-62.5: 이유가 설정이어야 한다: %s" % out)
                self.assertEqual(before, snapshot(self.tree, self.store), "AC-62.5: 미확정이면 아무것도 만들지 않는다")

    def test_ac63_1_link_makes_links_and_folders(self):
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(PASS, code, "AC-63.1: 링크를 만든 뒤의 검사가 통과해야 한다: %s" % out)
        for folder in FOLDERS:
            link = self.tree / "docs" / folder
            self.assertTrue(link.is_symlink(), "AC-63.1: 링크가 있어야 한다: %s" % folder)
            self.assertEqual(str(self.store / folder), os.path.realpath(str(link)), "AC-63.1: 링크가 문서 저장소로 가야 한다")
            self.assertTrue((self.store / folder).is_dir(), "AC-63.1: 문서 저장소에 폴더가 있어야 한다: %s" % folder)
        write(self.tree, "docs/spec/a.md", "내용\n")
        self.assertEqual("내용\n", (self.store / "spec" / "a.md").read_text(encoding="utf-8"), "AC-63.1: 쓴 문서가 문서 저장소에 있어야 한다")

    def test_ac63_1_link_fills_only_what_is_missing(self):
        self.link_all(self.tree)
        (self.tree / "docs" / "spec").unlink()
        (self.store / "adr").rmdir()
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(PASS, code, "AC-63.1: 없는 링크와 없는 폴더만 채우면 통과해야 한다: %s" % out)

    def test_ac63_1_link_from_a_subfolder_uses_the_root(self):
        (self.tree / "src").mkdir()
        code, out = self.workspace(self.tree / "src", "--link")
        self.assertEqual(PASS, code, "AC-63.1: 안의 폴더에서 돌려도 같아야 한다: %s" % out)
        self.assertFalse((self.tree / "src" / "docs").exists(), "AC-63.1: 안의 폴더에 docs를 만들지 않아야 한다")
        self.assertTrue((self.tree / "docs" / "spec").is_symlink(), "AC-63.1: 저장소의 뿌리에 만들어야 한다")

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "쓰기의 권한을 막을 수 없다")
    def test_ac63_1_docs_repository_that_cannot_be_written_fails(self):
        self.store.chmod(0o555)
        self.addCleanup(self.store.chmod, 0o755)
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(FAIL, code, "AC-63.1: 만들지 못하면 실패해야 한다: %s" % out)
        self.assertIn("실패: workspace", out, "AC-63.1: 만들지 못한 이유를 말해야 한다: %s" % out)
        self.assertNotIn("Traceback", out, "AC-63.1: 이유가 스크립트의 오류로 보이지 않아야 한다: %s" % out)

    def test_ac63_2_link_never_changes_what_exists(self):
        write(self.tree, "docs/spec/a.md", "원본\n")
        (self.tree / "docs" / "adr").symlink_to(self.tmp / "gone")
        write(self.tree, "docs/plan", "파일\n")
        write(self.store, "journal/j.md", "일지\n")
        before = snapshot(self.tree, self.store)
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(FAIL, code, "AC-63.2: 바꾸지 못하는 것이 있으면 실패해야 한다: %s" % out)
        for folder in ("spec", "adr", "plan"):
            self.assertIn("docs/%s" % folder, out, "AC-63.2: 남은 문제를 말해야 한다: %s" % out)
        after = snapshot(self.tree, self.store)
        self.assertEqual(before, {k: after.get(k) for k in before}, "AC-63.2: 있던 것은 그대로여야 한다")

    def test_ac63_2_docs_that_is_a_link_is_left_alone(self):
        away = self.tmp / "away"
        away.mkdir()
        (self.tree / "docs").symlink_to(away)
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(FAIL, code, "AC-63.2: docs가 링크이면 실패해야 한다: %s" % out)
        self.assertEqual([], list(away.iterdir()), "AC-63.2: 링크의 너머에 만들지 않아야 한다")

    def test_ac63_3_links_do_not_show_in_git_status(self):
        self.workspace(self.tree, "--link")
        self.workspace(self.app, "--link")
        self.assertTrue((self.app / "docs" / "spec").is_symlink(), "AC-63.3: 전제: 링크가 있다")
        for repo in (self.tree, self.app):
            self.assertEqual("", self.status(repo), "AC-63.3: 링크가 git status에 나오지 않아야 한다")

    def test_ac63_3_link_that_git_still_shows_fails(self):
        write(self.tree, ".gitignore", "!/docs/spec\n")
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(FAIL, code, "AC-63.3: 저장소의 .gitignore가 링크를 드러내면 실패로 알려야 한다: %s" % out)
        self.assertIn("docs/spec", out, "AC-63.3: 드러난 링크를 말해야 한다: %s" % out)

    def test_ac63_4_new_file_in_a_real_folder_still_shows(self):
        self.workspace(self.tree, "--link")
        write(self.app, "docs/spec/a.md")
        self.assertEqual("?? docs/spec/a.md", self.status(self.app), "AC-63.4: 진짜 폴더의 새 문서는 보여야 한다")


class Decisions(Workspace):
    def test_adr0009_1_home_mark_in_the_value_is_expanded(self):
        self.store.rename(self.home / "store")
        self.setting("~/store")
        code, out = self.workspace(self.tree, "--link")
        self.assertEqual(PASS, code, "ADR-0009 규칙 1: `~`를 풀어야 한다: %s" % out)
        self.assertIn(str(self.home / "store"), out, "ADR-0009 규칙 1: 푼 경로를 말해야 한다: %s" % out)

    def test_adr0009_2_subfolder_does_not_change_the_answer(self):
        self.setting(self.store)
        for root, expected in ((self.app, FAIL), (self.tree, PASS)):
            self.link_all(root)
            (root / "src").mkdir()
            code, out = self.workspace(root / "src")
            self.assertEqual(expected, code, "ADR-0009 규칙 2: 안의 폴더에서도 worktree를 알아내야 한다: %s" % out)

    def test_adr0009_3_check_without_link_changes_nothing(self):
        self.setting(self.store)
        before = snapshot(self.app, self.tree, self.store)
        for cwd in (self.app, self.tree):
            for args in ((), ("--docs-only",)):
                code, out = self.workspace(cwd, *args)
                self.assertEqual(FAIL, code, "ADR-0009 규칙 3: 링크가 없으면 실패한다: %s" % out)
        self.assertEqual(before, snapshot(self.app, self.tree, self.store), "ADR-0009 규칙 3: 검사는 아무것도 바꾸지 않아야 한다")

    def test_adr0009_4_other_commands_do_not_read_the_setting(self):
        write(self.tree, "docs/spec/05-mine.md", "| AC-5.1 | MUST | **반드시** 한**다** |\n")
        write(self.tree, "docs/plan/05-mine.md", "AC-5.1\n")
        write(self.tree, "src.txt", "change\n")
        self.git(self.app, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.git(self.app, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        commands = (("journal", "--slice", "05-mine"), ("slice",), ("trace", "--no-tests"), ("keywords",))
        before = [self.run_check(self.tree, *c) for c in commands]
        for value in (self.store, "~nobody-here/x"):
            self.setting(value)
            self.assertEqual(before, [self.run_check(self.tree, *c) for c in commands], "ADR-0009 규칙 4: 설정이 다른 명령의 결과를 바꾸지 않아야 한다")

    def test_adr0009_5_exclude_has_two_lines_once_in_the_common_folder(self):
        self.setting(self.store)
        exclude = self.app / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("*.log", encoding="utf-8")
        self.workspace(self.tree, "--link")
        self.workspace(self.tree, "--link")
        lines = exclude.read_text(encoding="utf-8").splitlines()
        self.assertEqual("*.log", lines[0], "ADR-0009 규칙 5: 있던 줄을 바꾸지 않아야 한다")
        expected = [line for f in FOLDERS for line in ("/docs/%s" % f, "!/docs/%s/" % f)]
        self.assertEqual(expected, lines[1:], "ADR-0009 규칙 5: 폴더마다 두 줄이 한 번씩 있어야 한다")


RELEASE_060 = "tstack--v0.6.0"
MANIFEST = "plugins/tstack/.claude-plugin/plugin.json"


class Release060(unittest.TestCase):
    def test_ac67_1_release_tag_has_tstack_version_0_6_0(self):
        """태그가 있으면 태그의 매니페스트를 본다. 태그의 앞에는 태그로 만들 작업 트리의 매니페스트를 본다."""
        shown = subprocess.run(
            ["git", "show", "refs/tags/%s:%s" % (RELEASE_060, MANIFEST)], cwd=str(support.ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        tagged = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", "refs/tags/%s" % RELEASE_060], cwd=str(support.ROOT), capture_output=True, text=True,
        ).returncode == 0
        manifest = shown.stdout if tagged else (support.ROOT / MANIFEST).read_text(encoding="utf-8")
        self.assertEqual("0.6.0", json.loads(manifest).get("version"), "AC-67.1: 릴리스의 version은 0.6.0이어야 한다 (태그가 있는가: %s)" % tagged)


if __name__ == "__main__":
    unittest.main()
