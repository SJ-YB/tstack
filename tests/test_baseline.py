"""출처의 기록의 검사가 기준의 태그를 읽는지 검사한다. Spec 03의 목표 34 (AC-34.1 ~ AC-34.4). ADR-0006.

검사의 논리는 `scripts/provenance.py`에 있다 (ADR-0004 규칙 12).
테스트는 임시의 git 저장소에서 상태를 만든다: 태그의 내용과 작업 트리의 내용이 다르다.
"""
import ast
import subprocess
import tempfile
import unittest
from pathlib import Path

import support

import provenance  # scripts/provenance.py

ROOT = support.ROOT
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
SOURCE = b"source\n"
EDITED = b"edited\n"
TO = "plugins/p/skills/s/SKILL.md"


def git(repo, *args):
    done = subprocess.run(GIT + list(args), cwd=str(repo), capture_output=True, text=True)
    assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stderr)
    return done.stdout


def write(repo, rel, data):
    path = Path(repo) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def record(changed=None, tag="p--v1.0.0"):
    """플러그인 p의 옮긴 파일 하나의 기록. 출처의 내용은 SOURCE다."""
    return {
        "source": {},
        "baseline": {"p": tag},
        "files": [{"from": "s", "to": TO, "blob": provenance.git_blob_hash(SOURCE), "changed": changed}],
    }


def repo_with_tag(tmp, at_tag, after_tag=None):
    """TO의 내용이 at_tag인 커밋에 태그 p--v1.0.0을 단다. after_tag가 있으면 그 뒤에 커밋한다."""
    repo = Path(tmp) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo, TO, at_tag)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "release")
    git(repo, "tag", "p--v1.0.0")
    if after_tag is not None:
        write(repo, TO, after_tag)
        git(repo, "commit", "-q", "-am", "after the release")
    return repo


class Ac34BaselineTag(unittest.TestCase):
    def test_ac34_1_checker_reads_the_content_at_the_baseline_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=EDITED, after_tag=SOURCE)
            found = provenance.content_problems(record(), repo)
        self.assertEqual(
            ["AC-3.2: 내용이 출처와 다른데 바꾼 이유가 없다: %s" % TO], found,
            "AC-34.1: 작업 트리는 출처와 같고 태그는 다르다. 검사는 태그의 내용을 봐야 한다",
        )

    def test_adr0006_1_checker_does_not_read_the_working_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=SOURCE)
            write(repo, TO, EDITED)
            found = provenance.content_problems(record(), repo)
        self.assertEqual([], found, "ADR-0006 규칙 1: 커밋하지 않은 작업 트리의 변경은 검사의 대상이 아니다")

    def test_ac34_2_change_after_the_baseline_tag_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=SOURCE, after_tag=EDITED)
            found = provenance.content_problems(record(), repo)
        self.assertEqual([], found, "AC-34.2: 기준의 태그의 뒤에 바뀐 파일은 changed가 null이어도 통과해야 한다")

    def test_ac34_3_difference_at_the_baseline_tag_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=EDITED)
            found = provenance.content_problems(record(), repo)
        self.assertEqual(
            ["AC-3.2: 내용이 출처와 다른데 바꾼 이유가 없다: %s" % TO], found,
            "AC-34.3: 태그의 내용이 출처와 다르고 changed가 null이면 실패해야 한다",
        )

    def test_ac34_3_reason_and_missing_file_at_the_baseline_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=SOURCE)
            with_reason = provenance.content_problems(record(changed="고쳤다"), repo)
            missing = record()
            missing["files"][0]["to"] = "plugins/p/skills/s/GONE.md"
            gone = provenance.content_problems(missing, repo)
        self.assertEqual(
            ["ADR-0002 규칙 5: 내용이 출처와 같은데 바꾼 이유가 있다: %s" % TO], with_reason,
            "AC-34.3: ADR-0002의 규칙 5도 태그의 내용으로 본다",
        )
        self.assertEqual(
            ["AC-3.2: 옮긴 파일이 기준의 태그 p--v1.0.0에 없다: plugins/p/skills/s/GONE.md"], gone,
            "AC-34.3: 태그에 없는 옮긴 파일을 찾아야 한다",
        )

    def test_ac34_4_missing_baseline_tag_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=SOURCE)
            found = provenance.content_problems(record(tag="p--v9.9.9"), repo)
        self.assertEqual(
            ["ADR-0006 규칙 3: 기준의 태그가 저장소에 없다: p--v9.9.9. 전체의 역사와 태그를 받는다"], found,
            "AC-34.4: 기준의 태그가 없으면 통과가 아니고 실패다",
        )

    def test_adr0006_3_missing_baseline_entry_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = repo_with_tag(tmp, at_tag=SOURCE)
            no_entry = record()
            no_entry["baseline"] = {}
            found = provenance.content_problems(no_entry, repo)
        self.assertEqual(
            ["ADR-0006 규칙 2: 플러그인 p의 기준의 태그가 기록의 baseline에 없다"], found,
            "ADR-0006 규칙 3: 기준의 태그를 모르면 통과가 아니고 실패다",
        )


class Adr0006Record(unittest.TestCase):
    def test_adr0006_3_this_repository_reads_every_plugin_at_its_baseline_tag(self):
        found = [p for p in provenance.content_problems(provenance.load(ROOT), ROOT) if p.startswith("ADR-0006")]
        self.assertEqual(
            [], found,
            "ADR-0006 규칙 3: 이 저장소의 검사가 기준의 태그를 읽지 못했다. AC-3.2의 테스트는 이 문제를 보지 않는다",
        )

    def test_adr0006_2_record_names_the_baseline_tags(self):
        self.assertEqual(
            {"tstack": "tstack--v0.2.2", "explain-diff": "explain-diff--v0.1.1"},
            provenance.load(ROOT).get("baseline"),
            "ADR-0006 규칙 2: 기록의 baseline은 플러그인마다 기준의 태그를 가져야 한다",
        )

    def test_adr0006_5_checker_uses_only_the_standard_library_and_git(self):
        path = ROOT / "scripts" / "provenance.py"
        found = [top for rel, top in support.non_stdlib_imports(ROOT) if rel == "scripts/provenance.py"]
        self.assertEqual([], found, "ADR-0006 규칙 5: scripts/provenance.py는 표준 라이브러리만 import한다")
        calls = [
            node.args[0].elts[0].value
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "run"
            and node.args and isinstance(node.args[0], ast.List) and node.args[0].elts
            and isinstance(node.args[0].elts[0], ast.Constant)
        ]
        self.assertEqual({"git"}, set(calls), "ADR-0006 규칙 5: 바깥의 프로그램은 git만 부른다. 기준의 태그는 git으로 읽는다")


if __name__ == "__main__":
    unittest.main()
