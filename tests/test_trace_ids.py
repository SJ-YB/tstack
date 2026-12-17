"""여러 테스트의 폴더, 번호가 있는 ID, `keywords --slice`를 검사한다. Spec 06의 목표 64."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

CHECK = support.ROOT / "plugins" / "tstack" / "skills" / "t-mode" / "scripts" / "tstack-check.py"
PASS, FAIL, UNDECIDED = 0, 1, 2
S, OTHER = "06-mine", "12-other"


def rows(*ids):
    return "".join("| %s | MUST | **반드시** 한**다**. |\n" % i for i in ids)


def code_with(*names):
    return "".join("def test_%s_x(): pass\n" % n for n in names)


class Documents(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, *args):
        done = subprocess.run([sys.executable, str(CHECK)] + list(args), cwd=str(self.root), capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def slice(self, name, acs, plan, rules=()):
        link = "[도메인](../domain/%s.md)\n" % name if rules else ""
        self.write("docs/spec/%s.md" % name, link + rows(*acs))
        self.write("docs/plan/%s.md" % name, plan + "\n")
        if rules:
            self.write("docs/domain/%s.md" % name, rows(*rules))


class SeveralTestFolders(Documents):
    def setUp(self):
        super().setUp()
        self.slice(S, ["AC-06-1.1", "AC-06-1.2"], "AC-06-1.1, AC-06-1.2")
        self.write("ml/tests/test_a.py", code_with("ac_06_1_1"))
        self.write("api/tests/test_b.py", code_with("ac_06_1_2"))

    def test_ac64_1_names_of_all_folders_are_joined(self):
        for args in (("--tests", "ml/tests", "api/tests"), ("--tests", "ml/tests", "--tests", "api/tests")):
            code, out = self.check("trace", "--slice", S, *args)
            self.assertEqual(PASS, code, "AC-64.1: 두 폴더의 테스트를 합쳐서 봐야 한다: %s" % out)
            self.assertIn("테스트가 있는 ID 2/2", out, "AC-64.1: 두 ID를 모두 세야 한다: %s" % out)

    def test_ac64_1_one_folder_is_not_enough(self):
        for folder, missing in (("ml/tests", "AC-06-1.2"), ("api/tests", "AC-06-1.1")):
            code, out = self.check("trace", "--slice", S, "--tests", folder)
            self.assertEqual(FAIL, code, "AC-64.1: 한 폴더만 주면 빠진 ID가 있다: %s" % out)
            self.assertIn(missing, out, "AC-64.1: 빠진 ID를 말해야 한다: %s" % out)

    def test_ac64_1_default_folder_does_not_change(self):
        self.write("src/test/test_c.py", code_with("ac_06_1_1", "ac_06_1_2"))
        code, out = self.check("trace", "--slice", S)
        self.assertEqual(PASS, code, "AC-64.1: --tests가 없으면 src/test를 본다: %s" % out)

    def test_ac64_2_missing_folder_is_undecided(self):
        code, out = self.check("trace", "--slice", S, "--tests", "ml/tests", "gone/tests", "api/tests")
        self.assertEqual(UNDECIDED, code, "AC-64.2: 폴더가 하나라도 없으면 미확정이다: %s" % out)
        self.assertIn("gone/tests", out, "AC-64.2: 없는 폴더를 말해야 한다: %s" % out)
        self.assertNotIn("ml/tests", out, "AC-64.2: 있는 폴더는 말하지 않아야 한다: %s" % out)


class NumberedIds(Documents):
    def trace(self, *args):
        return self.check("trace", "--tests", "tests", *args)

    def test_ac64_3_both_shapes_are_read_everywhere(self):
        self.slice(S, ["AC-06-11.3"], "AC-06-11.3, R-06-4", ["R-06-4"])
        self.slice(OTHER, ["AC-5.1"], "AC-5.1, R4", ["R4"])
        self.write("tests/test_a.py", code_with("ac_06_11_3", "r_06_4", "ac5_1", "r4"))
        code, out = self.trace()
        self.assertEqual(PASS, code, "AC-64.3: 두 모양의 ID를 모두 읽어야 한다: %s" % out)
        self.assertIn("수용 기준 2개, 규칙 2개, 테스트가 있는 ID 4/4", out, "AC-64.3: 네 ID를 모두 세야 한다: %s" % out)

    def test_ac64_3_missing_numbered_ids_are_reported(self):
        self.slice(S, ["AC-06-1.1"], "AC-06-9.9, R-06-9", ["R-06-4"])
        self.write("tests/test_a.py", code_with("other"))
        code, out = self.trace("--slice", S)
        self.assertEqual(FAIL, code, "AC-64.3: 빠진 ID가 있으면 실패해야 한다: %s" % out)
        for text in ("plan에 없다: AC-06-1.1", "plan에 없다: R-06-4", "plan이 없는 ID를 가리킨다: AC-06-9.9",
                     "plan이 없는 ID를 가리킨다: R-06-9", "`ac_06_1_1_`", "`r_06_4_`"):
            self.assertIn(text, out, "AC-64.3: 번호가 있는 ID의 문제를 말해야 한다: %s" % out)

    def test_ac64_3_numbered_id_defined_twice_is_reported(self):
        self.slice(S, ["AC-06-1.1", "AC-06-1.1"], "AC-06-1.1")
        code, out = self.check("trace", "--no-tests")
        self.assertEqual(FAIL, code, "AC-64.3: 두 번 정의하면 실패해야 한다: %s" % out)
        self.assertIn("두 번 정의됐다: AC-06-1.1", out, "AC-64.3: 겹친 ID를 말해야 한다: %s" % out)

    def test_ac64_3_ranges_cover_every_id_between(self):
        acs = ["AC-06-11.%d" % n for n in range(1, 13)]
        rules = ["R-06-%d" % n for n in range(1, 4)]
        for plan in ("AC-06-11.1 ~ AC-06-11.12. R-06-1 ~ R-06-3.", "AC-06-11.1 ~ 12, R-06-1 ~ 3"):
            self.slice(S, acs, plan, rules)
            code, out = self.check("trace", "--no-tests")
            self.assertEqual(PASS, code, "AC-64.3: 범위 %s를 읽어야 한다: %s" % (plan, out))

    def test_ac64_3_range_over_two_goals_covers_nothing_between(self):
        self.slice(S, ["AC-06-1.1", "AC-06-1.2", "AC-06-2.3"], "AC-06-1.1 ~ AC-06-2.3")
        code, out = self.check("trace", "--no-tests")
        self.assertEqual(FAIL, code, "AC-64.3: 목표가 다른 범위는 사이의 ID를 덮지 않아야 한다: %s" % out)
        self.assertIn("plan에 없다: AC-06-1.2", out, "AC-64.3: 덮이지 않은 ID를 말해야 한다: %s" % out)

    def owners(self, ids, name):
        """테스트 하나만 있을 때 테스트가 있는 것으로 세는 ID를 준다."""
        self.slice(S, [i for i in ids if i.startswith("AC")], ", ".join(ids), [i for i in ids if i.startswith("R")])
        self.write("tests/test_a.py", code_with(name))
        _, out = self.trace()
        return [i for i in ids if "테스트가 없다: %s\n" % i not in out]

    def test_ac64_4_a_test_belongs_to_one_id(self):
        names = {
            "AC-12.1": "ac12_1", "AC-1.3": "ac1_3", "AC-6.11": "ac6_11", "R4": "r4", "R12": "r12",
            "AC-12-1.3": "ac_12_1_3", "AC-1-21.3": "ac_1_21_3", "AC-06-11.3": "ac_06_11_3", "AC-06-1.1": "ac_06_1_1",
            "AC-61-1.3": "ac_61_1_3", "AC-06-1.12": "ac_06_1_12", "R-12-4": "r_12_4", "R-06-4": "r_06_4", "R-1-24": "r_1_24",
        }
        ids = list(names)
        for id_, name in names.items():
            with self.subTest(id_):
                self.assertEqual([id_], self.owners(ids, name), "AC-64.4: test_%s_x는 %s만의 테스트여야 한다" % (name, id_))


class KeywordsSlice(Documents):
    BAD = "\n반드시 한다.\n"

    def setUp(self):
        super().setUp()
        self.write("docs/spec/%s.md" % S, "[도메인](../domain/01-mine.md)\n" + rows("AC-06-1.1"))
        self.write("docs/plan/%s.md" % S, "[ADR](../adr/0001-mine.md#결정) AC-06-1.1\n")
        self.write("docs/domain/01-mine.md", rows("R-06-1"))
        self.write("docs/adr/0001-mine.md", rows("1"))
        for rel in ("spec/%s" % OTHER, "domain/02-other", "adr/0002-other"):
            self.write("docs/%s.md" % rel, self.BAD)

    def test_ac64_5_documents_of_other_slices_are_not_checked(self):
        code, out = self.check("keywords", "--slice", S)
        self.assertEqual(PASS, code, "AC-64.5: 다른 슬라이스의 문서는 보지 않아야 한다: %s" % out)
        self.assertIn("문서 3개", out, "AC-64.5: spec, domain, ADR의 3개를 봐야 한다: %s" % out)

    def test_ac64_5_own_and_linked_documents_are_checked(self):
        for rel in ("spec/%s" % S, "domain/01-mine", "adr/0001-mine"):
            with self.subTest(rel):
                path = self.root / "docs" / (rel + ".md")
                text = path.read_text(encoding="utf-8")
                path.write_text(text + self.BAD, encoding="utf-8")
                code, out = self.check("keywords", "--slice", S)
                path.write_text(text, encoding="utf-8")
                self.assertEqual(FAIL, code, "AC-64.5: 이 슬라이스의 %s는 봐야 한다: %s" % (rel, out))
                self.assertIn(rel, out, "AC-64.5: 문제의 문서를 말해야 한다: %s" % out)

    def test_ac64_5_without_slice_all_documents_are_checked(self):
        code, out = self.check("keywords")
        self.assertEqual(FAIL, code, "AC-64.5: --slice가 없으면 모두 본다: %s" % out)
        self.assertIn("문서 6개", out, "AC-64.5: 문서 6개를 봐야 한다: %s" % out)

    def test_ac64_5_missing_spec_is_undecided(self):
        code, out = self.check("keywords", "--slice", "07-none")
        self.assertEqual(UNDECIDED, code, "AC-64.5: 슬라이스의 spec이 없으면 미확정이다: %s" % out)
        self.assertIn("docs/spec/07-none.md", out, "AC-64.5: 없는 spec을 말해야 한다: %s" % out)


if __name__ == "__main__":
    unittest.main()
