"""`tstack-gather.py`를 검사한다. Spec 06의 목표 66(AC-66.1 ~ AC-66.8), ADR-0010.

테스트는 임시의 폴더를 만든다: 문서 저장소 `store`, 원천 `ml`과 `api`. 원천의 안에 tstack의 폴더가 있다.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

SCRIPTS = support.ROOT / "plugins" / "tstack" / "skills" / "t-mode" / "scripts"
GATHER = SCRIPTS / "tstack-gather.py"
PASS, FAIL, UNDECIDED = 0, 1, 2
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def tree(root):
    """폴더의 모든 파일의 경로와 내용을 준다. `.git`은 뺀다."""
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(Path(root).rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


class Gather(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.store, self.ml, self.api = (self.tmp / n for n in ("store", "ml", "api"))
        for path in (self.store, self.ml, self.api):
            path.mkdir()
        subprocess.run(GIT + ["init", "-q", "-b", "main"], cwd=str(self.store), check=True)
        self.table_path = self.tmp / "table.json"
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

    def write(self, root, rel, text):
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_gather(self, *args):
        done = subprocess.run([sys.executable, str(GATHER)] + [str(a) for a in args], cwd=str(self.tmp), env=self.env, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def draft(self, *extra):
        code, out = self.run_gather(
            "plan", "--to", self.store, "--from", "ml=%s" % self.ml, "--from", "api=%s" % self.api, "--out", self.table_path, *extra
        )
        self.assertEqual(PASS, code, out)
        self.out = out
        return self.load()

    def load(self):
        return json.loads(self.table_path.read_text(encoding="utf-8"))

    def save(self, table):
        self.table_path.write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")

    def apply(self):
        return self.run_gather("apply", self.table_path)

    def names(self, table=None):
        return {f["from"]: f["to"] for f in (table or self.load())["files"]}

    def refs(self, file, table=None):
        """파일 하나의 참조를 줄과 글자의 순서로 준다."""
        found = [r for r in (table or self.load())["references"] if r["file"] == file]
        return sorted(found, key=lambda r: (r["line"], r["col"]))

    def two_sources(self):
        """두 원천에 같은 번호의 문서가 있다. api의 슬라이스가 먼저 시작했다."""
        self.write(self.store, "brainstorming/06-old.md", "# 브레인스토밍 06\n\n- 상태: 2026-11-01\n")
        self.write(self.store, "spec/04-old.md", "# Spec 04\n")
        self.write(self.store, "adr/0003-old.md", "# ADR-0003\n")
        self.write(self.ml, "brainstorming/01-abc-7-deploy.md", "# 브레인스토밍 01. ABC-7\n\n- 상태: 2026-12-03\n")
        self.write(self.ml, "spec/01-abc-7-deploy.md", "# Spec 01. 배포\n\n- 상태: 2026-12-04\n\n[ADR-0001](../adr/0001-choose.md#결정)과 Domain 01.\n")
        self.write(self.ml, "plan/01-abc-7-deploy.md", "# Plan 01\n\n- 상태: 2026-12-04\n")
        self.write(self.ml, "adr/0001-choose.md", "# ADR-0001. 고른다\n\n- 상태: 2026-12-04\n")
        self.write(self.ml, "domain/01-words.md", "# Domain 01\n\n- 상태: 2026-12-04\n")
        self.write(self.ml, "journal/2026-12-03-01-abc-7-deploy.md", "# 일지\n")
        self.write(self.ml, "journal/2026-12-01.md", "# 옛 일지\n")
        self.write(self.api, "brainstorming/01-abc-7-serve.md", "# 브레인스토밍 01. ABC-7\n\n- 상태: 2026-12-02\n")
        self.write(self.api, "spec/01-abc-7-serve.md", "# Spec 01. 서빙\n\n- 상태: 2026-12-02\n")
        self.write(self.api, "adr/0001-serve.md", "# ADR-0001. 서빙\n\n- 상태: 2026-12-02\n")
        self.write(self.api, "journal/2026-12-01.md", "# 옛 일지\n")


class Plan(Gather):
    def test_ac66_1_draft_lists_every_file_and_writes_nothing_else(self):
        self.two_sources()
        before = [tree(p) for p in (self.store, self.ml, self.api)]
        table = self.draft()
        self.assertEqual(before, [tree(p) for p in (self.store, self.ml, self.api)], "AC-66.1: plan이 문서 저장소나 원천에 썼다")
        self.assertEqual(
            sorted("ml/" + f for f in tree(self.ml)) + sorted("api/" + f for f in tree(self.api)),
            sorted(n for n in self.names(table) if n.startswith("ml/")) + sorted(n for n in self.names(table) if n.startswith("api/")),
            "AC-66.1: 이관표에 원천의 모든 문서가 있어야 한다",
        )

    def test_ac66_1_table_inside_the_store_or_a_source_is_refused(self):
        self.two_sources()
        for where in (self.store, self.ml):
            code, out = self.run_gather("plan", "--to", self.store, "--from", "ml=%s" % self.ml, "--out", where / "t.json")
            self.assertEqual(UNDECIDED, code, "AC-66.1: 이관표를 %s에 쓰면 안 된다: %s" % (where.name, out))
            self.assertFalse((where / "t.json").exists(), "AC-66.1: 거절하고도 파일을 썼다")

    def test_ac66_1_bad_input_is_undecided(self):
        self.two_sources()
        for label, args in (  # 이름표는 출력에 나와야 하는 이유다
            ("원천의 폴더가 없다", ["--from", "ml=%s" % (self.tmp / "none")]),
            ("원천에 tstack의 문서가 없다", ["--from", "ml=%s" % (self.store / ".git")]),
            ("--from의 모양은", ["--from", str(self.ml)]),
            ("원천의 이름이 두 번 있다", ["--from", "ml=%s" % self.ml, "--from", "ml=%s" % self.api]),
            ("원천이 문서 저장소와 같다", ["--from", "ml=%s" % self.store]),
            ("--alias의 원천이 --from에 없다", ["--from", "ml=%s" % self.ml, "--alias", "web=웹"]),
        ):
            with self.subTest(label):
                code, out = self.run_gather("plan", "--to", self.store, "--out", self.table_path, *args)
                self.assertEqual(UNDECIDED, code, "AC-66.1: %s이면 미확정이어야 한다: %s" % (label, out))
                self.assertIn(label, out, "AC-66.1: 이유를 말해야 한다")

    def test_ac66_1_source_inside_the_store_is_read_once(self):
        """문서 저장소의 안의 저장소별 폴더도 원천이다. 문서 저장소의 폴더로 가는 링크는 원천의 문서가 아니다."""
        self.write(self.store, "old-app/spec/01-a.md", "# Spec 01\n")
        self.write(self.store, "spec/01-b.md", "# Spec 01\n")
        (self.store / "old-app" / "adr").symlink_to(self.store / "spec")
        code, out = self.run_gather("plan", "--to", self.store, "--from", "app=%s" % (self.store / "old-app"), "--out", self.table_path)
        self.assertEqual(PASS, code, out)
        self.assertEqual({"app/spec/01-a.md": "spec/02-a.md"}, self.names(), "AC-66.1: 링크의 너머의 문서는 세지 않는다")

    def test_ac66_2_numbers_continue_by_start_date(self):
        self.two_sources()
        self.assertEqual(
            {
                "api/brainstorming/01-abc-7-serve.md": "brainstorming/07-abc-7-serve.md",
                "api/spec/01-abc-7-serve.md": "spec/07-abc-7-serve.md",
                "api/adr/0001-serve.md": "adr/0004-serve.md",
                "api/journal/2026-12-01.md": "journal/2026-12-01-api.md",
                "ml/brainstorming/01-abc-7-deploy.md": "brainstorming/08-abc-7-deploy.md",
                "ml/spec/01-abc-7-deploy.md": "spec/08-abc-7-deploy.md",
                "ml/plan/01-abc-7-deploy.md": "plan/08-abc-7-deploy.md",
                "ml/adr/0001-choose.md": "adr/0005-choose.md",
                "ml/domain/01-words.md": "domain/01-words.md",
                "ml/journal/2026-12-03-01-abc-7-deploy.md": "journal/2026-12-03-08-abc-7-deploy.md",
                "ml/journal/2026-12-01.md": "journal/2026-12-01-ml.md",
            },
            self.names(self.draft()), "AC-66.2: 새 이름이 다르다",
        )

    def test_ac66_2_one_slice_with_two_old_numbers_gets_one_name(self):
        """식별자의 규칙의 앞의 문서다. 브레인스토밍과 spec의 번호와 티켓의 있음이 다르다."""
        self.write(self.ml, "brainstorming/04-abc-9-align.md", "# 브레인스토밍 04. ABC-9\n\n- 상태: 2026-12-02\n")
        self.write(self.ml, "spec/03-align.md", "# Spec 03\n\n- 상태: 2026-12-03\n\n브레인스토밍 04를 따른다. 슬라이스 `03-align`.\n")
        self.write(self.ml, "spec/04-other.md", "# Spec 04\n\n- 상태: 2026-12-01\n")
        self.write(self.api, "spec/01-x.md", "# Spec 01\n\n- 상태: 2026-12-09\n")
        table = self.draft()
        names = self.names(table)
        self.assertEqual("brainstorming/02-abc-9-align.md", names["ml/brainstorming/04-abc-9-align.md"], "AC-66.2")
        self.assertEqual("spec/02-abc-9-align.md", names["ml/spec/03-align.md"], "AC-66.2: 한 슬라이스는 이름이 하나다")
        self.assertEqual("spec/01-other.md", names["ml/spec/04-other.md"], "AC-66.2: 이름이 다른 슬라이스는 합치지 않는다")

    def test_ac66_2_two_slices_with_one_keyword_stay_apart(self):
        for number, day in (("01", "01"), ("02", "02")):
            self.write(self.ml, "spec/%s-deploy.md" % number, "# Spec %s\n\n- 상태: 2026-12-%s\n" % (number, day))
        self.write(self.api, "spec/01-x.md", "# Spec 01\n\n- 상태: 2026-12-09\n")
        names = self.names(self.draft())
        self.assertEqual(
            ["spec/01-deploy.md", "spec/02-deploy.md"], [names["ml/spec/01-deploy.md"], names["ml/spec/02-deploy.md"]],
            "AC-66.2: spec이 둘이면 키워드가 같아도 슬라이스가 둘이다",
        )

    def test_ac66_2_same_keyword_with_two_tickets_stays_apart(self):
        self.write(self.ml, "brainstorming/01-abc-1-deploy.md", "# 브레인스토밍 01. ABC-1\n\n- 상태: 2026-12-01\n")
        self.write(self.ml, "spec/02-abc-2-deploy.md", "# Spec 02. ABC-2\n\n- 상태: 2026-12-02\n")
        self.write(self.api, "spec/01-x.md", "# Spec 01\n\n- 상태: 2026-12-09\n")
        self.assertEqual("spec/02-abc-2-deploy.md", self.names(self.draft())["ml/spec/02-abc-2-deploy.md"], "AC-66.2: 티켓이 다르면 슬라이스가 다르다")

    def test_ac66_2_same_ticket_twice_is_two_slices(self):
        for number, name, day in (("01", "abc-5-first", "01"), ("02", "abc-5-again", "02")):
            self.write(self.ml, "spec/%s-%s.md" % (number, name), "# Spec %s. ABC-5\n\n- 상태: 2026-12-%s\n" % (number, day))
        self.write(self.api, "spec/01-x.md", "# Spec 01\n\n- 상태: 2026-12-09\n")
        names = self.names(self.draft())
        self.assertEqual(
            ["spec/01-abc-5-first.md", "spec/02-abc-5-again.md"], [names["ml/spec/01-abc-5-first.md"], names["ml/spec/02-abc-5-again.md"]],
            "AC-66.2: 한 티켓을 여러 번 한 작업은 따로 둔다",
        )

    def test_ac66_3_unresolved_and_suspicious_have_file_and_line(self):
        self.two_sources()
        self.write(self.ml, "spec/02-more.md", "# Spec 02\n\n- 상태: 2026-12-05\n\nADR-0099를 본다.\napi의 ADR-0001을 본다.\n")
        table = self.draft()
        missing, doubtful = self.refs("ml/spec/02-more.md", table)[-2:]
        self.assertEqual(("unresolved", 5, None), (missing["status"], missing["line"], missing["target"]), "AC-66.3: 풀리지 않은 참조")
        self.assertEqual(("suspicious", 6), (doubtful["status"], doubtful["line"]), "AC-66.3: 가까이에 다른 원천의 이름이 있다")
        for place in ("ml/spec/02-more.md:5", "ml/spec/02-more.md:6"):
            self.assertIn(place, self.out, "AC-66.3: 출력에도 파일과 줄이 있어야 한다: %s" % self.out)

    def test_ac66_3_doubtful_places_show_the_other_candidates(self):
        self.two_sources()
        self.write(self.ml, "spec/02-more.md", "# Spec 02\n\napi의 ADR-0001을 본다.\nADR-0007을 본다.\n")
        self.write(self.api, "adr/0007-only.md", "# ADR-0007\n")
        near, missing = self.refs("ml/spec/02-more.md", self.draft())[-2:]
        self.assertEqual(("ml/adr/0001-choose.md", ["api/adr/0001-serve.md"]), (near["target"], near["others"]), "AC-66.3: 다른 후보를 보여 준다")
        self.assertEqual(("unresolved", ["api/adr/0007-only.md"]), (missing["status"], missing["others"]), "AC-66.3: 후보가 하나여도 근거가 없으면 풀지 않는다")

    def test_ac66_3_name_nearby_is_not_enough_when_this_source_has_two(self):
        self.two_sources()
        self.write(self.ml, "adr/0001-second.md", "# ADR-0001\n\n- 상태: 2026-12-04\n")
        self.write(self.ml, "spec/02-more.md", "# Spec 02\n\napi와 비교했다. ADR-0001\n")
        self.assertEqual("suspicious", self.refs("ml/spec/02-more.md", self.draft())[-1]["status"], "AC-66.3: 이 원천에 같은 번호가 둘이면 이름만으로 정하지 않는다")

    def test_ac66_3_journal_name_is_not_the_domain_with_the_same_name(self):
        self.two_sources()
        self.write(self.ml, "domain/02-abc-8-more.md", "# Domain 02\n")
        self.write(self.ml, "spec/02-abc-8-more.md", "# Spec 02\n\n일지 2026-12-05-02-abc-8-more 스텝 1\n`02-abc-8-more`\n")
        dated, bare = self.refs("ml/spec/02-abc-8-more.md", self.draft())[-2:]
        self.assertEqual(("resolved", "ml/spec/02-abc-8-more.md"), (dated["status"], dated["target"]), "AC-66.3: 날짜가 있으면 일지다")
        self.assertEqual("suspicious", bare["status"], "AC-66.3: 날짜가 없으면 domain의 이름과 섞인다")

    def test_ac66_3_list_that_names_another_source_is_suspicious(self):
        """한 줄에 다른 원천의 문서를 나열한 글이다. 하나는 티켓으로 풀린다. 다른 하나는 이 원천에도 있는 번호다."""
        self.two_sources()
        self.write(self.api, "plan/02-abc-8-x.md", "# Plan 02. ABC-8\n")
        self.write(self.ml, "spec/05-abc-8-y.md", "# Spec 05. ABC-8\n\n저쪽의 plan 02, 그리고 길게 적은 설명이 사이에 있다. spec 01\nspec 01\n")
        other, listed, alone = self.refs("ml/spec/05-abc-8-y.md", self.draft())[-3:]
        self.assertEqual(("api/plan/02-abc-8-x.md", "resolved"), (other["target"], other["status"]), "AC-66.3: 같은 티켓으로 풀린다")
        self.assertEqual(["suspicious", "resolved"], [listed["status"], alone["status"]], "AC-66.3: 같은 줄의 다른 참조가 다른 원천이면 의심스럽다")

    def test_ac66_3_far_end_of_a_list_is_suspicious_like_its_head(self):
        """원천의 이름은 목록의 앞에 한 번만 나온다. 뒤의 번호는 이름에서 멀다."""
        self.two_sources()
        self.write(self.ml, "spec/05-s.md", "# Spec 05\n\napi의 ADR-0001과 길게 적은 설명이 사이에 있다. 이 설명은 원천의 이름에서 번호를 멀리 떨어지게 하려고 적은 글이다. spec 01\n")
        head, tail = self.refs("ml/spec/05-s.md", self.draft())[-2:]
        self.assertEqual(["suspicious", "suspicious"], [head["status"], tail["status"]], "AC-66.3: 목록의 뒤도 의심스럽다")
        self.assertEqual(["api/spec/01-abc-7-serve.md"], tail["others"], "AC-66.3: 다른 후보를 보여 준다")

    def test_ac66_3_one_word_for_many_sources_is_never_certain(self):
        """`그쪽`처럼 여러 원천을 부르는 말이다. 같은 별칭을 원천마다 준다."""
        self.two_sources()
        web = self.tmp / "web"
        self.write(web, "adr/0001-web.md", "# ADR-0001\n")
        self.write(web, "spec/05-s.md", "# Spec 05\n\n그쪽 domain 01과 그쪽 ADR-0001\n그쪽 spec 01\n")
        table = self.draft("--from", "web=%s" % web, "--alias", "ml=그쪽", "--alias", "api=그쪽", "--alias", "web=그쪽")
        domain, adr, spec = self.refs("web/spec/05-s.md", table)[-3:]
        self.assertEqual(("ml/domain/01-words.md", "resolved"), (domain["target"], domain["status"]), "AC-66.3: 후보가 하나다")
        self.assertEqual(("suspicious", 2), (adr["status"], len(adr["others"])), "AC-66.3: 이 원천에도 있는 번호다")
        self.assertEqual(("suspicious", 1), (spec["status"], len(spec["others"])), "AC-66.3: 두 원천에 있는 번호다")

    def test_ac66_3_name_that_is_not_a_source_makes_the_line_suspicious(self):
        """원천이 아닌 저장소의 문서를 가리키는 글이다. 이 원천에도 같은 번호가 있다."""
        self.two_sources()
        self.write(self.ml, "spec/05-s.md", "# Spec 05\n\ntool 레포의 기록을 찾았다. spec 01의 용어, 그리고 긴 설명이 사이에 있고 또 있고 또 있고 또 있다. ADR-0001\ntool-check와 spec 01\nspec 01은 tool의 앞이다\n")
        before = [r["status"] for r in self.refs("ml/spec/05-s.md", self.draft())[-4:]]
        self.assertEqual(["resolved"] * 4, before, "이름을 주지 않으면 표시가 없다")
        refs = self.refs("ml/spec/05-s.md", self.draft("--not-source", "tool"))[-4:]
        self.assertEqual(["suspicious", "suspicious", "resolved", "resolved"], [r["status"] for r in refs], "AC-66.3: 원천이 아닌 이름의 뒤다")
        self.assertIn("tool", refs[0]["why"], "AC-66.3: 이유에 그 이름이 있다")

    def test_ac66_2_given_start_date_changes_the_order(self):
        """문서의 머리에 다른 일의 날짜가 먼저 나오면 스크립트가 시작한 날짜를 틀린다."""
        self.two_sources()
        self.assertEqual("adr/0004-serve.md", self.names(self.draft())["api/adr/0001-serve.md"])
        table = self.draft("--started", "api/adr/0001-serve.md=2026-12-09")
        names = self.names(table)
        self.assertEqual(("adr/0005-serve.md", "adr/0004-choose.md"), (names["api/adr/0001-serve.md"], names["ml/adr/0001-choose.md"]), "AC-66.2")
        for bad in ("api/adr/0009-none.md=2026-12-09", "api/adr/0001-serve.md=어제", "api/adr/0001-serve.md"):
            code, out = self.run_gather("plan", "--to", self.store, "--from", "api=%s" % self.api, "--out", self.table_path, "--started", bad)
            self.assertEqual(UNDECIDED, code, "AC-66.2: %s: %s" % (bad, out))
            self.assertIn("--started", out)

    def test_ac66_3_source_and_number_point_to_the_brainstorming(self):
        self.two_sources()
        self.write(self.api, "spec/05-s.md", "# Spec 05\n\nml 01의 Q5\n")
        ref = self.refs("api/spec/05-s.md", self.draft())[-1]
        self.assertEqual("ml/brainstorming/01-abc-7-deploy.md", ref["target"], "AC-66.3: 슬라이스를 가리키면 대상은 브레인스토밍이다")

    def test_ac66_3_range_that_is_no_longer_continuous_is_suspicious(self):
        for n, day in (("0001", "01"), ("0002", "03")):
            self.write(self.ml, "adr/%s-m.md" % n, "# ADR-%s\n\n- 상태: 2026-12-%s\n" % (n, day))
        self.write(self.api, "adr/0001-a.md", "# ADR-0001\n\n- 상태: 2026-12-02\n")
        self.write(self.ml, "spec/01-s.md", "# Spec 01\n\nADR-0001~0002\n")
        found = self.refs("ml/spec/01-s.md", self.draft())[1:]
        self.assertEqual(["suspicious", "suspicious"], [r["status"] for r in found], "AC-66.3: 0001~0002가 0001~0003이 되면 사이에 남의 ADR이 있다")

    def test_ac66_3_shared_number_of_two_kinds_is_suspicious(self):
        self.two_sources()
        self.write(self.ml, "spec/01-abc-7-deploy.md", "# Spec 01\n\n- 상태: 2026-12-04\n\nSpec·Domain 01을 승인했다.\n")
        self.assertEqual("suspicious", self.refs("ml/spec/01-abc-7-deploy.md", self.draft())[-1]["status"], "AC-66.3: Spec의 번호는 바뀌지 않은 채 남는다")

    def test_ac66_3_link_to_a_file_outside_the_documents_is_listed(self):
        self.two_sources()
        self.write(self.ml, "spec/02-more.md", "# Spec 02\n\n[코드](../../src/a.py) [웹](https://example.com/docs/adr/0001-choose.md) [위](#목표)\n")
        table = self.draft()
        self.assertEqual([("ml/spec/02-more.md", 3, "../../src/a.py")], [(o["file"], o["line"], o["text"]) for o in table["outside_links"]], "AC-66.3: 문서의 밖으로 가는 링크")

    def test_ac66_4_ticket_in_two_sources_is_listed(self):
        self.two_sources()
        self.write(self.ml, "spec/02-abc-8-solo.md", "# Spec 02. ABC-8\n")
        table = self.draft()
        self.assertEqual(
            [("abc-7", ["api/01-abc-7-serve", "ml/01-abc-7-deploy"])], [(s["ticket"], sorted(s["slices"])) for s in table["split"]],
            "AC-66.4: 두 원천에 있는 티켓만 적어야 한다",
        )
        self.assertIn("abc-7", self.out, "AC-66.4: 출력에도 있어야 한다")

    def test_ac66_4_ticket_written_only_in_the_head_counts(self):
        self.write(self.ml, "spec/01-deploy.md", "# Spec 01\n\n- 티켓: [ABC-7](https://example.com) (상위 ABC-1)\n")
        self.write(self.api, "spec/01-abc-7-serve.md", "# Spec 01. ABC-7\n")
        self.assertEqual(["abc-7"], [s["ticket"] for s in self.draft()["split"]], "AC-66.4")


class References(Gather):
    """AC-66.5. 문서를 옮긴 뒤의 글을 본다."""

    def moved(self, body, name="spec/05-s.md", *extra):
        """ml의 문서 하나에 글을 넣고 취합한 뒤의 글을 준다. ml의 번호는 모두 하나 이상 커진다."""
        self.write(self.store, "spec/09-z.md", "# Spec 09\n")
        self.write(self.store, "domain/03-z.md", "# Domain 03\n")
        self.write(self.store, "adr/0020-z.md", "# ADR-0020\n")
        for n in (1, 2, 3):
            self.write(self.ml, "adr/000%d-m%d.md" % (n, n), "# ADR-000%d\n\n- 상태: 2026-12-0%d\n" % (n, n))
        self.write(self.ml, "domain/01-words.md", "# Domain 01\n\n- 상태: 2026-12-01\n")
        self.write(self.ml, "brainstorming/05-s.md", "# 브레인스토밍 05\n\n- 상태: 2026-12-01\n")
        self.write(self.ml, "journal/2026-12-01.md", "# 옛 일지\n")
        self.write(self.ml, "journal/2026-12-02-05-s.md", "# 일지\n")
        self.write(self.api, "adr/0007-a.md", "# ADR-0007\n\n- 상태: 2026-12-09\n")
        self.write(self.ml, name, body)
        table = self.draft(*extra)
        code, out = self.apply()
        self.assertEqual(PASS, code, out)
        return (self.store / self.names(table)["ml/" + name]).read_text(encoding="utf-8")

    def test_ac66_5_each_shape_of_reference_is_rewritten(self):
        cases = (
            ("제목", "# Spec 05. 글", "# Spec 10. 글"),
            ("낱말과 번호", "ADR-0001과 ADR 0002, Domain 01, 브레인스토밍 05의 6절", "ADR-0021과 ADR 0022, Domain 04, 브레인스토밍 10의 6절"),
            ("이어 적은 번호", "ADR-0001·0003, ADR-0001~0003", "ADR-0021·0023, ADR-0021~0023"),
            ("링크", "[ADR-0001](../adr/0001-m1.md#결정)", "[ADR-0021](../adr/0021-m1.md#결정)"),
            ("글이 번호뿐인 링크", "ADR [0002](../adr/0002-m2.md), [0003](../adr/0003-m3.md)", "ADR [0022](../adr/0022-m2.md), [0023](../adr/0023-m3.md)"),
            ("경로", "`docs/adr/0002-m2.md`와 `docs/spec/05-s.md`", "`docs/adr/0022-m2.md`와 `docs/spec/10-s.md`"),
            ("슬라이스의 식별자", "`05-s`의 일지 2026-12-02-05-s의 스텝 3", "`10-s`의 일지 2026-12-02-10-s의 스텝 3"),
            ("줄여 쓴 경로", "`docs/adr/0001`–`0003`, `docs/adr/0001~0003-…`, `docs/spec/05-…`", "`docs/adr/0021`–`0023`, `docs/adr/0021~0023-…`, `docs/spec/10-…`"),
            ("원천의 이름과 번호", "ML 05의 Q5, ml 레포 05", "ML 10의 Q5, ml 레포 10"),
            ("슬라이스의 번호", "05의 D7, 슬라이스 05 스텝 33, slice `05` 사본", "10의 D7, 슬라이스 10 스텝 33, slice `10` 사본"),
            ("두 자리의 ADR", "ADR 02 승인, ADR-03", "ADR 0022 승인, ADR-0023"),
            ("옛 일지의 파일", "`docs/journal/2026-12-01.md`와 `2026-12-01.md`", "`docs/journal/2026-12-01-ml.md`와 `2026-12-01-ml.md`"),
            ("옛 일지", "일지 2026-12-01의 스텝 4, [2026-12-01](../journal/2026-12-01.md)", "일지 2026-12-01-ml의 스텝 4, [2026-12-01-ml](../journal/2026-12-01-ml.md)"),
        )
        got = self.moved("\n".join(c[1] for c in cases) + "\n").splitlines()
        for (label, _, want), line in zip(cases, got):
            with self.subTest(label):
                self.assertEqual(want, line, "AC-66.5: %s" % label)

    def test_ac66_5_what_is_not_a_reference_stays(self):
        lines = [
            "# 글", "브레인스토밍 6절, 브레인스토밍 1 절, TechSpec 10절", "spec 12개와 plan 10건, 브레인스토밍 05행", "test_adr0001_x", "AC-1.2, R1, D5",
            "https://example.com/blob/main/docs/adr/0001-m1.md", "`3.13-alpine3.23`", "2026-12-01에 시작했다", "ADR-00012", "포트 0001", "ML 05.3 버전, ml 05개", "ADR-003은 사내 위키의 것", "ADR의 `0001-01-01`부터, `0001-two-names`", "05 판매중, 스텝 05의 D3, 슬라이스 05개, 12-05의 D1", "ADR 02건",
        ]
        self.assertEqual(lines, self.moved("\n".join(lines) + "\n").splitlines(), "AC-66.5: 참조가 아닌 글을 바꿨다")

    def test_ac66_5_title_that_is_only_the_number(self):
        self.assertEqual("# 10. 글\n", self.moved("# 05. 글\n", "brainstorming/05-s.md"), "AC-66.5: 번호뿐인 제목")

    def test_ac66_5_name_or_alias_before_the_reference_finds_the_other_source(self):
        body = "# Spec 05\n\napi의 ADR-0007과 서빙 레포의 ADR-0007\n"
        self.assertIn("api의 ADR-0024과 서빙 레포의 ADR-0024", self.moved(body, "spec/05-s.md", "--alias", "api=서빙 레포"), "AC-66.5")

    def test_ac66_5_files_that_are_not_text_are_copied_as_they_are(self):
        blob = bytes(range(256))
        self.ml.joinpath("explain").mkdir()
        self.ml.joinpath("explain", "a.png").write_bytes(blob)
        self.moved("# Spec 05\r\n\r\nADR-0001\r\n")
        self.assertEqual(blob, self.store.joinpath("explain", "a.png").read_bytes(), "AC-66.5: 그림이 바뀌었다")

    def test_ac66_5_line_ends_stay(self):
        self.write(self.ml, "plan/05-s.md", "")
        self.ml.joinpath("plan", "05-s.md").write_bytes("# Plan 05\r\nADR-0001".encode())
        self.moved("# Spec 05\n")
        self.assertEqual("# Plan 10\r\nADR-0021".encode(), self.store.joinpath("plan", "10-s.md").read_bytes(), "AC-66.5: 줄의 끝이 바뀌었다")


class Apply(Gather):
    def test_ac66_6_sources_do_not_change(self):
        self.two_sources()
        before = [tree(self.ml), tree(self.api)]
        self.draft()
        self.assertEqual(PASS, self.apply()[0], "AC-66.6")
        self.assertEqual(before, [tree(self.ml), tree(self.api)], "AC-66.6: 원천이 바뀌었다")

    def test_ac66_7_existing_file_stops_everything(self):
        self.two_sources()
        self.draft()
        self.write(self.store, "domain/01-words.md", "남의 글\n")
        before = tree(self.store)
        code, out = self.apply()
        self.assertEqual(FAIL, code, "AC-66.7: 겹치는 파일이 있으면 실패해야 한다: %s" % out)
        self.assertIn("domain/01-words.md", out, "AC-66.7: 겹치는 파일을 말해야 한다")
        self.assertEqual(before, tree(self.store), "AC-66.7: 하나도 쓰지 않아야 한다")

    def test_ac66_7_broken_link_counts_as_an_existing_file(self):
        self.two_sources()
        self.draft()
        (self.store / "domain").mkdir()
        (self.store / "domain" / "01-words.md").symlink_to(self.tmp / "outside.md")
        code, out = self.apply()
        self.assertEqual(FAIL, code, "AC-66.7: 끊어진 링크도 있는 파일이다")
        self.assertIn("문서 저장소에 이미 있다: domain/01-words.md", out, "AC-66.7: 이유가 겹치는 파일이어야 한다")
        self.assertFalse((self.tmp / "outside.md").exists(), "AC-66.7: 링크의 너머에 썼다")

    def test_ac66_7_number_taken_after_the_draft_stops_everything(self):
        """초안의 뒤에 다른 세션이 그 번호로 킥오프를 했다. 파일 이름은 다르지만 번호가 겹친다."""
        self.two_sources()
        self.draft()
        self.write(self.store, "brainstorming/08-someone.md", "# 글\n")
        before = tree(self.store)
        code, out = self.apply()
        self.assertEqual(FAIL, code, "AC-66.7: 번호가 겹치면 실패해야 한다: %s" % out)
        self.assertIn("08", out, "AC-66.7")
        self.assertEqual(before, tree(self.store), "AC-66.7: 하나도 쓰지 않아야 한다")

    def test_ac66_7_target_outside_the_folders_is_refused(self):
        self.two_sources()
        table = self.draft()
        for bad in ("../x.md", "/tmp/x.md", "README.md", "spec/../../x.md", ".git/hooks/x"):
            with self.subTest(bad):
                next(f for f in table["files"] if f["from"] == "ml/journal/2026-12-01.md")["to"] = bad
                self.save(table)
                before = tree(self.store)
                code, out = self.apply()
                self.assertEqual(FAIL, code, "AC-66.7: %s에 쓰면 안 된다: %s" % (bad, out))
                self.assertIn("새 이름이 tstack의 폴더의 안이 아니다: %s" % bad, out, "AC-66.7: 이유가 경로여야 한다")
                self.assertEqual(before, tree(self.store), "AC-66.7")

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "root는 권한의 오류를 만나지 않는다")
    def test_ac66_7_write_error_leaves_no_half_copy(self):
        self.two_sources()
        self.draft()
        (self.store / "spec").chmod(0o555)
        self.addCleanup((self.store / "spec").chmod, 0o755)
        before = tree(self.store)
        code, out = self.apply()
        self.assertEqual(FAIL, code, "AC-66.7: 쓰지 못하면 실패해야 한다: %s" % out)
        self.assertEqual(before, tree(self.store), "AC-66.7: 쓰다가 실패하면 이번에 쓴 파일을 지운다")

    def test_ac66_7_two_files_with_one_new_name_are_refused(self):
        self.two_sources()
        table = self.draft()
        table["files"][0]["to"] = table["files"][1]["to"]
        self.save(table)
        before = tree(self.store)
        code, out = self.apply()
        self.assertEqual(FAIL, code, "AC-66.7: 두 문서가 한 파일에 쓰면 하나를 잃는다")
        self.assertIn("와 같다: ", out, "AC-66.7: 이유가 같은 이름이어야 한다")
        self.assertEqual(before, tree(self.store), "AC-66.7: 하나도 쓰지 않아야 한다")

    def test_ac66_8_date_only_journal_takes_the_source_name(self):
        self.two_sources()
        names = self.names(self.draft())
        self.assertEqual("journal/2026-12-01-ml.md", names["ml/journal/2026-12-01.md"], "AC-66.8")
        self.assertEqual("journal/2026-12-01-api.md", names["api/journal/2026-12-01.md"], "AC-66.8")


class Decisions(Gather):
    def test_adr0010_1_gathering_is_its_own_script(self):
        self.assertTrue(GATHER.is_file(), "ADR-0010 규칙 1: scripts/tstack-gather.py가 있어야 한다")
        check = (SCRIPTS / "tstack-check.py").read_text(encoding="utf-8")
        self.assertNotIn("gather", check, "ADR-0010 규칙 1: tstack-check.py에 취합이 있으면 안 된다")

    def test_adr0010_2_there_are_two_commands(self):
        out = self.run_gather("--help")[1]
        self.assertIn("{plan,apply}", out, "ADR-0010 규칙 2: 명령은 plan과 apply다: %s" % out)

    def test_adr0010_3_apply_follows_the_edited_table(self):
        """사람이 이름과 참조의 대상을 바꾸면 그대로 쓴다. 스크립트의 판단은 쓰지 않는다."""
        self.two_sources()
        table = self.draft()
        for entry in table["files"]:
            if entry["from"] == "ml/adr/0001-choose.md":
                entry["to"] = "adr/0042-renamed.md"
        spec = "ml/spec/01-abc-7-deploy.md"
        domain = next(r for r in table["references"] if r["file"] == spec and r["target"] == "ml/domain/01-words.md")
        domain.update(target="api/adr/0001-serve.md")
        self.save(table)
        code, out = self.apply()
        self.assertEqual(PASS, code, out)
        text = (self.store / "spec" / "08-abc-7-deploy.md").read_text(encoding="utf-8")
        self.assertIn("[ADR-0042](../adr/0042-renamed.md#결정)과 Domain 0004.", text, "ADR-0010 규칙 3: 이관표를 따라야 한다")

    def test_adr0010_3_source_changed_after_the_draft_is_refused(self):
        self.two_sources()
        self.draft()
        path = self.ml / "spec" / "01-abc-7-deploy.md"
        path.write_text(path.read_text(encoding="utf-8") + "뒤에 더한 줄\n", encoding="utf-8")
        before = tree(self.store)
        code, out = self.apply()
        self.assertEqual(FAIL, code, "ADR-0010 규칙 3: 승인한 글이 아니면 쓰지 않는다: %s" % out)
        self.assertEqual(before, tree(self.store), "ADR-0010 규칙 3")

    def test_adr0010_4_unresolved_reference_stops_until_it_is_decided(self):
        self.two_sources()
        self.write(self.ml, "spec/02-more.md", "# Spec 02\n\nADR-0099를 본다.\n")
        table = self.draft()
        before = tree(self.store)
        code, out = self.apply()
        self.assertEqual(FAIL, code, "ADR-0010 규칙 4: 풀리지 않은 참조가 있으면 실패해야 한다: %s" % out)
        self.assertIn("ml/spec/02-more.md:3", out, "ADR-0010 규칙 4: 남은 곳을 말해야 한다")
        self.assertEqual(before, tree(self.store), "ADR-0010 규칙 4: 하나도 쓰지 않아야 한다")
        for ref in table["references"]:
            if ref["status"] == "unresolved":
                ref["status"] = "keep"
        self.save(table)
        self.assertEqual(PASS, self.apply()[0], "ADR-0010 규칙 4: 그대로 두기로 정하면 통과한다")
        self.assertIn("ADR-0099", (self.store / self.names()["ml/spec/02-more.md"]).read_text(encoding="utf-8"), "ADR-0010 규칙 4")

    def test_adr0010_5_source_names_come_only_from_the_arguments(self):
        self.write(self.ml, "spec/01-a.md", "# Spec 01\n\n서빙 레포의 ADR-0007\n")
        self.write(self.api, "adr/0007-a.md", "# ADR-0007\n")
        self.assertEqual("unresolved", self.refs("ml/spec/01-a.md", self.draft())[-1]["status"], "ADR-0010 규칙 5: 모르는 별칭은 풀지 않는다")
        found = self.refs("ml/spec/01-a.md", self.draft("--alias", "api=서빙 레포"))[-1]
        self.assertEqual(("resolved", "api/adr/0007-a.md"), (found["status"], found["target"]), "ADR-0010 규칙 5: 인자로 받은 별칭으로 푼다")

    def test_adr0010_6_standard_library_and_git_only(self):
        source = ast.parse(GATHER.read_text(encoding="utf-8"))
        names = {a.name.split(".")[0] for n in ast.walk(source) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module.split(".")[0] for n in ast.walk(source) if isinstance(n, ast.ImportFrom)}
        self.assertEqual([], sorted(n for n in names if not support._is_stdlib(n)), "ADR-0010 규칙 6: 표준 라이브러리만 쓴다")
        runs = [n for n in ast.walk(source) if isinstance(n, ast.Call) and ast.unparse(n.func).startswith(("subprocess.", "os.system", "os.popen"))]
        for call in runs:
            self.assertRegex(ast.unparse(call), r"^subprocess\.run\(\['git'", "ADR-0010 규칙 6: git만 부른다")

    def test_adr0010_2_applied_table_stays_in_the_store(self):
        """옛 번호에서 새 번호를 찾을 때 쓴다. 같은 날 두 번 하면 이름이 겹치지 않는다."""
        self.two_sources()
        table = self.draft()
        self.assertEqual(PASS, self.apply()[0], "ADR-0010 규칙 2")
        self.write(self.tmp / "web", "spec/01-a.md", "# Spec 01\n")
        self.assertEqual(PASS, self.run_gather("plan", "--to", self.store, "--from", "web=%s" % (self.tmp / "web"), "--out", self.table_path)[0], "ADR-0010 규칙 2")
        self.assertEqual(PASS, self.apply()[0], "ADR-0010 규칙 2: 두 번째")
        left = sorted(p.name for p in self.store.glob("gathered-*.json"))
        self.assertEqual(2, len(left), "ADR-0010 규칙 2: 이관표가 둘 남아야 한다: %s" % left)
        self.assertRegex(left[0] + " " + left[1], r"^gathered-\d{4}-\d\d-\d\d-2\.json gathered-\d{4}-\d\d-\d\d\.json$", "ADR-0010 규칙 2")
        kept = json.loads((self.store / left[1]).read_text(encoding="utf-8"))
        self.assertEqual(table["files"], kept["files"], "ADR-0010 규칙 2: 쓴 이관표가 남아야 한다")


if __name__ == "__main__":
    unittest.main()
