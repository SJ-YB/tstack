"""스킬의 글이 일하는 자리를 만들고 검사하게 하는지 본다. Spec 06의 목표 65.

스킬의 글의 요구다. 글에 그 문장이 있는지 본다. 모델의 행동은 보지 않는다 (Spec 06의 "받아들인 한계" 11번).
글에 적힌 명령은 임시의 저장소에서 그대로 돌린다.
"""
import re
import subprocess
import unittest

import support
from test_workspace import FAIL, PASS, Workspace, write

ROOT = support.ROOT
TSTACK = ROOT / "plugins" / "tstack"
T_MODE = TSTACK / "skills" / "t-mode"
PLAYBOOKS = T_MODE / "playbooks"
PLACE = T_MODE / "references" / "workspace.md"
KICKOFF, DESIGN, TASK, FIX, WRAP_UP = (
    PLAYBOOKS / name for name in ("kickoff.md", "design-docs.md", "plan-task.md", "fix.md", "wrap-up.md")
)
GUIDE = TSTACK / "GUIDE.md"
CHECK = "`scripts/tstack-check.py workspace`"
CHECK_DOCS = "`scripts/tstack-check.py workspace --docs-only`"
STOP = "통과가 아니면 멈춘다 (`references/workspace.md`)"


def text(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def section(path, title):
    """`## 제목`이나 `### 제목`의 절의 글을 준다. 없으면 빈 글이다."""
    found = re.search(r"^#+ %s\n(.*?)(?=^##|\Z)" % re.escape(title), text(path), re.M | re.S)
    return found.group(1) if found else ""


def blocks(body):
    return re.findall(r"```bash\n(.*?)\n```", body, re.S)


class SkillText(Workspace, unittest.TestCase):
    def says(self, id_, path, *phrases, where=None):
        body = text(path) if where is None else section(path, where)
        missing = [p for p in phrases if p not in body]
        self.assertEqual([], missing, "%s: %s에 이 문장이 없다: %s" % (id_, path.relative_to(ROOT), missing))

    def in_order(self, id_, path, *phrases):
        self.says(id_, path, *phrases)
        places = [text(path).index(p) for p in phrases]
        self.assertEqual(sorted(places), places, "%s: %s의 순서가 다르다: %s" % (id_, path.relative_to(ROOT), phrases))

    def test_ac65_1_kickoff_makes_the_place_before_the_brainstorming(self):
        self.in_order(
            "AC-65.1", KICKOFF,
            CHECK_DOCS, "사용자가 식별자를 정한다",
            "설정이 켜졌으면 `references/workspace.md`의 \"자리를 만든다\"를 한다",
            "`docs/brainstorming/<슬라이스의 식별자>.md`를 쓴다",
        )
        self.says("AC-65.1", KICKOFF, "꺼졌으면 자리를 만들지 않는다")

    def test_ac65_1_number_comes_from_the_docs_repository(self):
        self.says("AC-65.1", KICKOFF, "설정이 켜졌으면 번호를 문서 저장소의 `brainstorming/`에서 본다")

    def test_ac65_1_number_is_read_again_right_before_the_file(self):
        """두 세션이 같은 때에 킥오프를 하는 경우를 줄인다 (Spec 06의 "받아들인 한계" 4번)."""
        self.says("AC-65.1", PLACE, "브레인스토밍의 파일을 쓰기 직전에 문서 저장소의 번호를 다시 본다", where="자리를 만든다")

    def test_ac65_2_one_worktree_per_repository_and_one_branch_name(self):
        self.says(
            "AC-65.2", PLACE,
            "작업이 바꾸는 코드 저장소마다 worktree를 하나 만든다",
            "모든 코드 저장소에서 같은 브랜치의 이름을 쓴다",
            "worktree마다 `scripts/tstack-check.py workspace --link`를 돌린다",
            where="자리를 만든다",
        )

    def test_ac65_3_code_playbooks_check_before_the_code(self):
        self.in_order("AC-65.3", TASK, "코드를 고치기 전에 " + CHECK + "를 돌린다", "가장 바깥의 테스트(수용 테스트)를 먼저 쓴다")
        self.in_order("AC-65.3", FIX, "코드를 고치기 전에 " + CHECK + "를 돌린다", "실패하는 테스트를 쓴다")

    def test_ac65_4_design_docs_checks_the_links_first(self):
        self.in_order("AC-65.4", DESIGN, CHECK_DOCS + "를 돌린다", "슬라이스의 브레인스토밍이 없으면", "spec → domain → ADR → plan의 순서로 쓴다")

    def test_ac65_5_wrap_up_checks_before_the_journal(self):
        self.in_order("AC-65.5", WRAP_UP, CHECK + "를 돌린다", "코드를 바꾸지 않은 스텝이면 `--docs-only`를 준다", "일지를 쓴다 (`references/journal-format.md`)")

    def test_ac65_6_documents_are_committed_after_all_code(self):
        self.says("AC-65.6", WRAP_UP, "코드 저장소가 여러 개면 모든 코드를 커밋한 뒤에 문서를 커밋한다")

    def test_ac65_7_new_ids_have_the_slice_number(self):
        self.says(
            "AC-65.7", PLACE,
            "새 수용 기준의 ID는 `AC-<슬라이스의 번호>-<목표>.<기준>`", "새 규칙의 ID는 `R-<슬라이스의 번호>-<규칙>`",
            "목표는 슬라이스마다 1부터 센다", where="문서를 쓴다",
        )
        for path in (T_MODE / "principles" / "trace-by-id.md", T_MODE / "references" / "doc-templates.md"):
            self.says("AC-65.7", path, "번호가 있는 ID", "`references/workspace.md`")

    def test_ac65_7_the_example_names_are_read_by_trace(self):
        """글의 예의 ID와 테스트의 이름을 그대로 쓰면 `trace`가 통과한다."""
        body = section(PLACE, "문서를 쓴다")
        pairs = re.findall(r"`((?:AC|R)-\d+-[\d.]+)` → `((?:ac|r)_[\d_]+)…`", body)
        self.assertEqual(["AC", "R"], [i.split("-")[0] for i, _ in pairs], "AC-65.7: 글에 ID와 테스트의 이름의 예가 하나씩 있어야 한다")
        (ac, ac_name), (rule, rule_name) = pairs
        write(self.app, "docs/spec/06-a.md", "| %s | MUST | 글 |\n" % ac)
        write(self.app, "docs/domain/01-a.md", "| %s | MUST | 글 | 곳 |\n" % rule)
        write(self.app, "docs/plan/06-a.md", "[domain](../domain/01-a.md) %s, %s\n" % (ac, rule))
        write(self.app, "tests/a.py", "def test_%sx(): pass\ndef test_%sx(): pass\n" % (ac_name, rule_name))
        code, out = self.run_check(self.app, "trace", "--tests", "tests", "--slice", "06-a")
        self.assertEqual(PASS, code, "AC-65.7: 글의 예를 trace가 읽어야 한다: %s" % out)

    def test_ac65_8_spec_head_lists_the_code_repositories(self):
        self.says("AC-65.8", PLACE, "spec의 머리에 `- 코드 저장소: <이름>, <이름>`을 적는다", where="문서를 쓴다")

    def test_ac65_9_skill_never_suggests_the_setting(self):
        self.says("AC-65.9", PLACE, "사용자에게 설정을 켜라고 묻거나 권하지 않는다")
        named = [
            str(path.relative_to(TSTACK)) for path in sorted((TSTACK / "skills").rglob("*.md"))
            if "tstack.docsRepo" in text(path) and path != PLACE
        ]
        self.assertEqual([], named, "AC-65.9: 설정의 이름은 workspace.md에만 있어야 한다")
        self.assertNotIn("git config", text(PLACE), "AC-65.9: 스킬의 글에 설정을 켜는 명령이 있으면 안 된다")

    def test_ac65_10_guide_commands_turn_the_setting_on_and_off(self):
        """GUIDE의 명령 4개를 적힌 순서대로 돌린다: 켠다, 이 저장소만 다른 값, 이 저장소만 끈다, 모두 끈다."""
        commands = blocks(section(GUIDE, "여러 저장소의 문서를 한 곳에 모은다 (선택)"))
        self.assertEqual(4, len(commands), "AC-65.10: GUIDE의 설정의 절에 명령이 4개 있어야 한다: %s" % commands)
        stores = []
        for command in commands[:2]:
            name = command.split()[-1]
            self.assertTrue(name.startswith("~/"), "AC-65.10: 값의 예가 `~/`로 시작해야 한다: %s" % command)
            stores.append(self.home / name[2:])
            stores[-1].mkdir(parents=True)
            self.git(stores[-1], "init", "-q")
        other = self.repo("other")

        def answers(command):
            done = subprocess.run(["bash", "-c", command], cwd=str(self.app), env=self.env, capture_output=True, text=True)
            self.assertEqual(0, done.returncode, "AC-65.10: 명령이 실패했다: %s: %s" % (command, done.stderr))
            found = []
            for repo in (self.app, other):
                code, out = self.workspace(repo, "--docs-only")
                found.append(next((i for i, s in enumerate(stores) if code == FAIL and "문서 저장소 %s)" % s in out), "꺼졌다" if "꺼졌다" in out else out))
            return found

        seen = [answers(command) for command in commands]
        self.assertEqual(
            [[0, 0], [1, 0], ["꺼졌다", 0], ["꺼졌다", "꺼졌다"]], seen,
            "AC-65.10: 명령마다 이 저장소와 다른 저장소의 설정이 글과 같아야 한다",
        )

    def test_ac65_11_domain_rule_takes_the_number_of_the_slice_that_adds_it(self):
        self.says(
            "AC-65.11", PLACE, "여러 슬라이스가 쓰는 domain에 규칙을 더하면 규칙을 더하는 슬라이스의 번호를 쓴다",
            "이미 있는 규칙의 ID는 바꾸지 않는다", where="문서를 쓴다",
        )

    def test_ac65_12_stop_when_the_check_does_not_pass(self):
        self.says(
            "AC-65.12", PLACE, "문서와 코드를 쓰지 않고 멈춘다", "이유와 고치는 방법을 사용자에게 말한다",
            where="통과가 아닐 때",
        )
        for path in (DESIGN, TASK, FIX, WRAP_UP):
            self.says("AC-65.12", path, STOP)

    def test_ac65_12_every_reason_of_the_check_has_a_row(self):
        """`workspace`가 출력하는 이유마다 고치는 방법의 줄이 있다."""
        body = section(PLACE, "통과가 아닐 때")
        for reason in ("원래의 작업 트리다", "없다", "진짜 폴더다", "다른 곳으로 가는 링크다", "미확정"):
            self.assertRegex(body, r"(?m)^\| [^|]*%s" % reason, "AC-65.12: 이유의 줄이 없다: %s" % reason)

    def test_ac65_13_commit_names_the_paths(self):
        self.says(
            "AC-65.13", PLACE, "자기의 슬라이스의 문서의 경로만 준다", "`index.lock`", "기다린 뒤에 다시 커밋한다",
            "잠금 파일은 지우지 않는다", where="문서를 커밋한다",
        )

    def test_ac65_13_commit_command_leaves_the_documents_of_others(self):
        """글의 명령을 그대로 돌린다. 다른 세션이 이미 올린 문서는 커밋에 들지 않는다."""
        found = blocks(section(PLACE, "문서를 커밋한다"))
        self.assertEqual(1, len(found), "AC-65.13: 문서를 커밋하는 명령의 블록이 하나여야 한다")
        write(self.store, "spec/07-others.md")
        self.git(self.store, "add", "spec/07-others.md")
        write(self.store, "spec/06-mine.md")
        command = found[0].replace("<문서 저장소>", str(self.store)).replace("<경로>", "spec/06-mine.md").replace("<메시지>", "mine")
        done = subprocess.run(["bash", "-ec", command], cwd=str(self.tree), env=self.env, capture_output=True, text=True)
        self.assertEqual(0, done.returncode, "AC-65.13: 글의 명령이 실패했다: %s" % done.stderr)
        self.assertEqual("spec/06-mine.md", self.git(self.store, "show", "--name-only", "--format="), "AC-65.13: 자기의 문서만 커밋해야 한다")
        self.assertEqual("A  spec/07-others.md", self.status(self.store), "AC-65.13: 남의 문서는 그대로여야 한다")

    def test_ac65_14_docs_repository_keeps_one_branch_and_one_folder(self):
        self.says("AC-65.14", PLACE, "문서 저장소의 브랜치를 바꾸지 않는다", "문서 저장소의 worktree를 만들지 않는다", where="문서를 커밋한다")

    def test_ac65_15_shared_documents_are_read_again_before_the_edit(self):
        self.says(
            "AC-65.15", PLACE, "여러 슬라이스가 쓰는 domain이나 ADR은 고치기 직전에 파일을 다시 읽는다",
            "필요한 줄만 고친다", where="문서를 쓴다",
        )
