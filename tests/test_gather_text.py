"""취합의 playbook과, 킥오프가 취합을 부르는 글을 검사한다. Spec 06의 AC-66.9 ~ AC-66.11.

스킬의 글의 요구다. 글에 그 문장이 있는지 본다. 모델의 행동은 보지 않는다 (Spec 06의 "받아들인 한계" 11번).
글에 적힌 명령은 임시의 저장소에서 그대로 돌린다.
"""
import re
import shlex
import subprocess
import sys
import unittest

import support
from test_gather import GATHER, PASS, Gather
from test_workspace import Workspace, write

T_MODE = support.ROOT / "plugins" / "tstack" / "skills" / "t-mode"
PLAYBOOK = T_MODE / "playbooks" / "gather.md"
KICKOFF = T_MODE / "playbooks" / "kickoff.md"
PLACE = T_MODE / "references" / "workspace.md"
REAL, ELSEWHERE = "진짜 폴더다", "다른 곳으로 가는 링크다"


def text(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class GatherText(Gather, unittest.TestCase):
    def says(self, id_, path, *phrases):
        missing = [p for p in phrases if p not in text(path)]
        self.assertEqual([], missing, "%s: %s에 이 문장이 없다: %s" % (id_, path.relative_to(support.ROOT), missing))

    def in_order(self, id_, path, *phrases):
        self.says(id_, path, *phrases)
        places = [text(path).index(p) for p in phrases]
        self.assertEqual(sorted(places), places, "%s: 순서가 다르다: %s" % (id_, phrases))

    def test_ac66_9_approval_comes_before_apply(self):
        self.in_order(
            "AC-66.9", PLAYBOOK, "`scripts/tstack-gather.py plan ", "풀리지 않은 참조를 모두 읽는다", "의심스러운 참조를 모두 읽는다",
            "이관표를 사용자에게 보여 주고 승인을 받는다", "승인의 앞에는 적용하지 않는다", "`scripts/tstack-gather.py apply ",
        )
        self.says("AC-66.9", PLAYBOOK, "승인의 뒤에 이관표를 고쳤으면 다시 승인을 받는다")

    def test_ac66_9_sources_outside_git_are_told_first(self):
        self.in_order(
            "AC-66.9", PLAYBOOK, "git에 없는 문서가 있으면 먼저 사용자에게 알린다", "`scripts/tstack-gather.py plan ", "`scripts/tstack-gather.py apply ",
        )
        self.two_sources()
        self.draft()
        self.assertIn("git에 없는 문서", self.out, "AC-66.9: 글이 말하는 출력이 스크립트에 있어야 한다")

    def test_ac66_9_the_written_commands_work(self):
        """글의 명령의 자리에 값을 넣어서 돌린다."""
        self.two_sources()
        values = {"<문서 저장소>": self.store, "<이름>": "ml", "<폴더>": self.ml, "<부르는 말>": "ML 레포", "<이관표>": self.table_path}
        commands = re.findall(r"`scripts/tstack-gather\.py ((?:plan|apply) [^`]+)`", text(PLAYBOOK))
        self.assertEqual(["plan", "apply"], [c.split()[0] for c in commands], "AC-66.9: 글에 명령이 둘이어야 한다")
        for command in commands:
            for mark, value in values.items():
                command = command.replace(mark, str(value))
            self.assertNotRegex(command, r"<[^>]+>", "AC-66.9: 값을 모르는 자리가 있다")
            done = subprocess.run([sys.executable, str(GATHER)] + shlex.split(command), env=self.env, capture_output=True, text=True)
            self.assertEqual(PASS, done.returncode, "AC-66.9: 글의 명령이 실패했다: %s: %s" % (command, done.stdout + done.stderr))
        self.assertTrue(list(self.store.glob("gathered-*.json")), "AC-66.9: 적용이 끝나지 않았다")

    def test_ac66_9_the_written_words_are_the_words_of_the_table(self):
        """글이 AI에게 고치게 하는 열과 값이 이관표의 것과 같다."""
        self.two_sources()
        self.write(self.ml, "spec/02-more.md", "# Spec 02\n\nADR-0099\n")
        table = self.draft()
        self.says("AC-66.9", PLAYBOOK, "`target`", "`status`", "`others`", "`resolved`", "`keep`", "`split`")
        missing = next(r for r in table["references"] if r["status"] == "unresolved")
        self.assertLessEqual({"target", "status", "others"}, set(missing), "AC-66.9: 이관표에 그 열이 없다")
        self.assertIn("split", table, "AC-66.9")
        missing.update(status="resolved", target="ml/adr/0001-choose.md")
        self.save(table)
        self.assertEqual(PASS, self.apply()[0], "AC-66.9: 글대로 고치면 적용된다")

    def test_ac66_9_aliases_are_looked_for(self):
        """빠진 별칭은 참조를 표시 없이 틀리게 한다. 그래서 초안의 앞에 찾는다."""
        self.in_order("AC-66.9", PLAYBOOK, "바로 앞에 나오는 말을 세어서 별칭을 찾는다", "`scripts/tstack-gather.py plan ")
        self.two_sources()
        self.write(self.ml, "spec/05-s.md", "# Spec 05\n\nDAG ADR-0001\n")
        self.assertEqual("resolved", self.refs("ml/spec/05-s.md", self.draft())[-1]["status"], "별칭이 없으면 표시가 없다")
        table = self.draft("--alias", "api=DAG")
        self.assertEqual("suspicious", self.refs("ml/spec/05-s.md", table)[-1]["status"], "AC-66.9: 별칭을 주면 의심스러운 참조가 된다")

    def test_ac66_9_originals_are_moved_only_after_the_commit(self):
        """git에 없는 원본을 커밋의 앞에 치우면 사본이 하나도 남지 않는 경우가 있다."""
        self.in_order("AC-66.9", PLAYBOOK, "`scripts/tstack-gather.py apply ", "문서 저장소를 커밋하기 전에는 원본을 치우지 않는다", "사용자가 맡긴 때에만 AI가 옮긴다")

    def test_ac66_9_options_of_the_script_are_in_the_playbook(self):
        """글에 적은 선택지가 스크립트에 있다."""
        self.says("AC-66.9", PLAYBOOK, "`--not-source <말>`", "`--started <원천의 이름>/<폴더>/<파일>=<날짜>`", "번호를 정한 기록")
        self.two_sources()
        self.draft("--not-source", "tool", "--started", "ml/adr/0001-choose.md=2026-12-05")

    def test_ac66_9_originals_stay_and_the_user_decides(self):
        self.says("AC-66.9", PLAYBOOK, "원본을 지우지 않는다", "원본이 남아 있는 동안 그 코드 저장소에서 `workspace`가 실패한다")

    def test_ac66_10_split_work_is_merged_only_by_the_user(self):
        self.says(
            "AC-66.10", PLAYBOOK, "`split`의 작업을 사용자에게 보여 준다", "하나로 합칠지는 사용자가 작업마다 고른다",
            "고르지 않은 작업은 합치지 않는다",
        )

    def test_ac66_11_kickoff_proposes_the_gathering(self):
        self.in_order(
            "AC-66.11", KICKOFF, "`scripts/tstack-check.py workspace --docs-only`", "**취합**(`gather.md`)을 제안한다",
            "`docs/brainstorming/<슬라이스의 식별자>.md`를 쓴다",
        )
        self.says("AC-66.11", KICKOFF, "하지 않으면 그 저장소에서 설정을 끄거나 멈춘다", "그 저장소의 문서의 수와 git에 없는 문서의 수를 함께 말한다")
        self.says("AC-66.11", PLAYBOOK, "지금의 작업이 바꾸지 않는 코드 저장소도 찾는다")
        self.says("AC-66.11", KICKOFF, "\"%s\"" % REAL, "\"%s\"" % ELSEWHERE, "할지는 사용자가 정한다")
        self.says("AC-66.11", PLACE, "그 코드 저장소에서도 취합(`playbooks/gather.md`)을 제안한다", "취합(`playbooks/gather.md`)")


class KickoffSeesTheFolders(Workspace, unittest.TestCase):
    def test_ac66_11_the_check_prints_the_words_the_kickoff_looks_for(self):
        self.setting(self.store)
        write(self.app, "docs/spec/01-a.md")
        (self.app / "docs" / "adr").symlink_to(self.tmp)
        out = self.workspace(self.app, "--docs-only")[1]
        for words in ("docs/spec: " + REAL, "docs/adr: " + ELSEWHERE):
            self.assertIn(words, out, "AC-66.11: 킥오프의 글이 찾는 말이 workspace의 출력에 있어야 한다")


del Gather, Workspace  # 물려받은 클래스의 테스트가 이 모듈에서 다시 돌지 않게 한다

if __name__ == "__main__":
    unittest.main()
