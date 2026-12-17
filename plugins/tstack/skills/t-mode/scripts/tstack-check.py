#!/usr/bin/env python3
"""tstack의 검사. 글로 쓴 규칙을 실행할 수 있는 검사로 바꾼 것이다.

  trace     spec과 domain의 ID가 plan과 테스트의 이름에 모두 있는가
  keywords  문서의 RFC 2119 키워드가 규칙대로 쓰였는가
  journal   오늘의 일지가 이 변경과 함께 바뀌었는가
  slice     이 브랜치가 쓴 일지에서 세션의 슬라이스를 찾는다
            docs/journal이 다른 git 저장소에 있으면 일지의 `브랜치:` 줄에서 찾는다
  workspace 일하는 자리가 맞는가: worktree인가, docs의 링크가 설정의 문서 저장소로 가는가
            git의 설정 tstack.docsRepo가 없으면 늘 통과한다
  self      t-mode의 색인과 파일이 맞는가

끝의 코드: 0은 통과, 1은 실패, 2는 검사할 수 없음(미확정).
표준 라이브러리만 쓴다.
"""
import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

PASS, FAIL, INCONCLUSIVE = 0, 1, 2
TEXT_SUFFIXES = {
    ".java", ".kt", ".kts", ".groovy", ".scala", ".py", ".js", ".jsx", ".ts",
    ".tsx", ".go", ".rs", ".rb", ".cs", ".swift", ".php", ".hurl", ".feature",
}


def read(path):
    return Path(path).read_text(encoding="utf-8")


def report(name, problems, summary):
    if problems:
        print(f"실패: {name}")
        for p in problems:
            print(f"  - {p}")
        print(f"  ({summary})")
        return FAIL
    print(f"통과: {name} ({summary})")
    return PASS


def inconclusive(name, why):
    print(f"미확정: {name}. {why}")
    return INCONCLUSIVE


# ------------------------------------------------------------------ git

def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True)


def changed_paths(status):
    """`git status --porcelain`의 출력에서 경로를 뺀다."""
    return [line[3:].split(" -> ")[-1].strip('"') for line in status.stdout.splitlines()]


def docs_repo(docs):
    """`<docs>/journal`이 다른 git 저장소에 있으면 문서의 폴더의 실제 경로를 준다. 아니면 None이다 (ADR-0008 규칙 1)."""
    journal = os.path.join(docs, "journal")
    if not os.path.isdir(journal):
        return None
    here = git("rev-parse", "--show-toplevel")
    there = git("-C", journal, "rev-parse", "--show-toplevel")
    if here.returncode != 0 or there.returncode != 0 or here.stdout == there.stdout:
        return None
    return os.path.dirname(os.path.realpath(journal))


# ---------------------------------------------------------------- trace

# ID의 모양은 둘이다. 옛 ID: AC-11.3, R4. 번호가 있는 ID: AC-06-11.3, R-06-4 (앞의 번호는 슬라이스의 번호다).
AC_ROW = re.compile(r"^\|\s*(AC-(?:\d+-)?\d+\.\d+)\s*\|")
R_ROW = re.compile(r"^\|\s*(R(?:-\d+-)?\d+)\s*\|")
AC_RANGE = re.compile(r"AC-(\d+)\.(\d+)\s*[~∼-]\s*(?:AC-)?(?:\1\.)?(\d+)")
R_RANGE = re.compile(r"\bR(\d+)\s*[~∼-]\s*R?(\d+)\b")
AC_ONE = re.compile(r"AC-\d+\.\d+")
R_ONE = re.compile(r"(?<![A-Za-z0-9])R\d+(?![0-9A-Za-z])")
NUMBERED_ONE = re.compile(r"(?<![A-Za-z0-9])(?:AC-\d+-\d+\.\d+|R-\d+-\d+)(?![0-9A-Za-z])")
NUMBERED_RANGE = re.compile(r"(?<![A-Za-z0-9])(AC-\d+-\d+\.|R-\d+-)(\d+)\s*[~∼]\s*(?:\1)?(\d+)(?![\d.-]*\d)")

DOMAIN_LINK = re.compile(r"\]\((?:\.\./|\./)*domain/([^)#\s/]+\.md)(?:#[^)]*)?\)")
ADR_LINK = re.compile(r"\]\((?:\.\./|\./)*adr/([^)#\s/]+\.md)(?:#[^)]*)?\)")


def defined_ids(files, row):
    ids, dup = [], []
    for f in files:
        for line in read(f).splitlines():
            m = row.match(line)
            if m:
                (dup if m.group(1) in ids else ids).append(m.group(1))
    return ids, dup


def ids_in_text(text):
    found = set(AC_ONE.findall(text)) | set(R_ONE.findall(text)) | set(NUMBERED_ONE.findall(text))
    for major, a, b in AC_RANGE.findall(text):
        found |= {f"AC-{major}.{n}" for n in range(int(a), int(b) + 1)}
    for a, b in R_RANGE.findall(text):
        found |= {f"R{n}" for n in range(int(a), int(b) + 1)}
    for head, a, b in NUMBERED_RANGE.findall(text):
        found |= {f"{head}{n}" for n in range(int(a), int(b) + 1)}
    return found


def test_token(id_):
    if id_.count("-") == 2:
        return re.sub(r"[-.]", "_", id_.lower()) + "_"
    if id_.startswith("AC-"):
        return "ac" + id_[3:].replace(".", "_") + "_"
    return id_.lower() + "_"


def linked(files, link):
    """문서들이 링크한 domain이나 ADR의 파일 이름을 준다."""
    return {name for f in files for name in link.findall(read(f))}


def cmd_trace(args):
    docs = Path(args.docs)
    all_specs, all_domains, all_plans = (sorted((docs / d).glob("*.md")) for d in ("spec", "domain", "plan"))
    specs, domains, plans = all_specs, all_domains, all_plans
    if args.slice:
        spec = docs / "spec" / f"{args.slice}.md"
        if spec not in all_specs:
            return inconclusive("trace", f"슬라이스의 spec이 없다: {spec}")
        specs = [spec]
        plans = [p for p in all_plans if p.name == spec.name]
        mine = linked(specs + plans, DOMAIN_LINK)
        domains = [d for d in all_domains if d.name in mine]
    acs, dup_ac = defined_ids(specs, AC_ROW)
    rules, dup_r = defined_ids(domains, R_ROW)
    ids = acs + rules
    if not ids:
        return inconclusive("trace", f"{docs}/spec과 {docs}/domain의 표에 ID가 없다")
    problems = [f"ID가 두 번 정의됐다: {d}" for d in dup_ac + dup_r]

    if plans:
        planned = set()
        for p in plans:
            planned |= ids_in_text(read(p))
        problems += [f"plan에 없다: {i}" for i in ids if i not in planned]
        known = set(defined_ids(all_specs, AC_ROW)[0] + defined_ids(all_domains, R_ROW)[0])
        problems += [f"plan이 없는 ID를 가리킨다: {i}" for i in sorted(planned - known)]
    else:
        problems.append(f"{docs}/plan에 문서가 없다")

    tested = "보지 않았다 (--no-tests)"
    if not args.no_tests:
        folders = [Path(t) for t in args.tests or ["src/test"]]
        absent = [str(t) for t in folders if not t.is_dir()]
        if absent:
            return inconclusive("trace", f"테스트의 폴더가 없다: {', '.join(absent)}. 문서만 보려면 --no-tests")
        blob = "\n".join(
            read(f).lower() for t in folders for f in t.rglob("*")
            if f.is_file() and f.suffix in TEXT_SUFFIXES
        )
        missing = [
            i for i in ids
            if not re.search(r"(?<![a-z0-9])" + re.escape(test_token(i)), blob)
        ]
        problems += [f"이름에 `{test_token(i)}`가 있는 테스트가 없다: {i}" for i in missing]
        tested = f"테스트가 있는 ID {len(ids) - len(missing)}/{len(ids)}"
    return report("trace", problems, f"수용 기준 {len(acs)}개, 규칙 {len(rules)}개, {tested}")


# ------------------------------------------------------------- keywords

BOLD = re.compile(r"\*\*[^*]+\*\*")
LEVEL_ROW = re.compile(r"^\|\s*([A-Za-z0-9.\-]+)\s*\|\s*(MUST NOT|MUST|SHOULD|MAY)\s*\|(.*)$")
LEVEL_WORD = {"MUST": "반드시", "MUST NOT": "절대", "SHOULD": "권장한다", "MAY": "수 있다"}
CODE = re.compile(r"`[^`]*`")
QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")


def requirement_lines(text):
    """요구가 있을 수 있는 줄만 준다. 읽는 법, 상태의 줄, 코드 블록은 뺀다."""
    skip_section = in_code = False
    for no, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if line.startswith("#"):
            skip_section = "읽는 법" in line
            continue
        if skip_section or re.match(r"^- (상태|읽는 법)\s*:", line):
            continue
        yield no, line


def cmd_keywords(args):
    files = [Path(f) for f in args.files]
    docs = Path(args.docs)
    if args.slice and not files:
        spec, plan = (docs / d / f"{args.slice}.md" for d in ("spec", "plan"))
        if not spec.is_file():
            return inconclusive("keywords", f"슬라이스의 spec이 없다: {spec}")
        own = [f for f in (spec, plan) if f.is_file()]
        files = [spec]
        for sub, link in (("domain", DOMAIN_LINK), ("adr", ADR_LINK)):
            names = linked(own, link)
            files += [f for f in sorted((docs / sub).glob("*.md")) if f.name in names]
    if not files:
        for sub in ("spec", "domain", "adr"):
            files += sorted((docs / sub).glob("*.md"))
    if not files:
        return inconclusive("keywords", "검사할 문서가 없다")
    problems, counts = [], {"반드시": 0, "절대": 0, "권장한다": 0, "MAY": 0}
    for f in files:
        for no, line in requirement_lines(read(f)):
            where = f"{f}:{no}"
            bolds = " ".join(BOLD.findall(line))
            plain = QUOTED.sub("", CODE.sub("", BOLD.sub("", line)))
            counts["반드시"] += bolds.count("반드시")
            counts["절대"] += bolds.count("절대")
            counts["권장한다"] += bolds.count("권장한다")
            counts["MAY"] += bolds.count("수 있다")
            for word in ("반드시", "절대"):
                if word in plain:
                    problems.append(f"{where} 굵지 않은 \"{word}\". 요구면 굵게 쓰고, 설명이면 다른 말을 쓴다")
            if re.search(r"수\s*(있|없)", plain):
                problems.append(f"{where} 허용(MAY)이 아닌 \"수 있다/없다\". 능력과 가능성에는 다른 말을 쓴다")
            m = LEVEL_ROW.match(line)
            if m:
                id_, level, rest = m.groups()
                rest_bold = " ".join(BOLD.findall(rest))
                if LEVEL_WORD[level] not in rest_bold:
                    problems.append(f"{where} {id_}의 수준은 {level}인데 문장에 굵은 \"{LEVEL_WORD[level]}\"가 없다")
                if level == "MUST" and "절대" in rest_bold and "반드시" not in rest_bold:
                    problems.append(f"{where} {id_}의 수준은 MUST인데 문장은 금지다")
    summary = f"문서 {len(files)}개, " + ", ".join(f"{k} {v}" for k, v in counts.items())
    return report("keywords", problems, summary)


# -------------------------------------------------------------- journal

# 번호는 두 자리부터이고 끝이 없다. 날짜로 시작하는 이름은 식별자가 아니다 (ADR-0005 규칙 1).
SLICE_ID = r"(?![0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9a-z]))(?:0|[1-9][0-9]*)[0-9]-[a-z0-9]+(?:-[a-z0-9]+)*"
NEW_JOURNAL = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-(" + SLICE_ID + r")\.md$")
DEFAULT_BRANCH = "refs/remotes/origin/HEAD"


def own_documents(paths, docs, slice_id):
    """문서 저장소의 경로에서 이 슬라이스의 문서만 `<docs>/<폴더>/<파일>`의 모양으로 준다."""
    own = []
    for path in paths:
        folder, name = os.path.split(path)
        dated = NEW_JOURNAL.match(name)
        if (dated.group(1) if dated else os.path.splitext(name)[0]) == slice_id:
            own.append(f"{docs}/{os.path.basename(folder)}/{name}")
    return own


def cmd_journal(args):
    if not args.slice:
        return inconclusive("journal", "--slice가 없다. 세션의 슬라이스를 준다 (`tstack-check.py slice`)")
    if not re.fullmatch(SLICE_ID, args.slice):
        return inconclusive("journal", f"--slice {args.slice}는 슬라이스의 식별자의 모양(예: 03-journal-by-slice)이 아니다")
    date = args.date or datetime.date.today().isoformat()
    journal = f"{args.docs}/journal/{date}-{args.slice}.md"
    status = git("status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        return inconclusive("journal", "git 저장소가 아니다")
    changed = changed_paths(status)
    other = docs_repo(args.docs)
    if other:
        there = git("-C", other, "status", "--porcelain", "--untracked-files=all", "--", ".")
        changed += own_documents(changed_paths(there), args.docs, args.slice)
    if not changed:
        last = git("log", "-1", "--name-only", "--format=").stdout.split()
        if journal in last:
            return report("journal", [], f"작업 트리가 깨끗하다. 마지막 커밋에 {journal}이 있다")
        return report("journal", [], "작업 트리가 깨끗하다. 기록할 변경이 없다")
    if journal in changed:
        steps = len(re.findall(r"^## 스텝 \d+", read(journal), re.M)) if Path(journal).exists() else 0
        return report("journal", [], f"{journal}이 바뀌었다. 스텝 {steps}개. 바뀐 파일 {len(changed)}개")
    return report(
        "journal",
        [f"바뀐 파일이 {len(changed)}개인데 {journal}은 바뀌지 않았다. 커밋의 전에 일지를 쓴다"],
        "일지는 스텝마다 쓴다",
    )


# ---------------------------------------------------------------- slice

def journal_slices(paths, docs):
    """경로의 목록에서 `<docs>/journal/`의 새 일지의 슬라이스의 식별자를 모은다. 옛 일지는 세지 않는다."""
    folder = f"{docs}/journal/"
    found = set()
    for path in paths:
        if path.startswith(folder) and "/" not in path[len(folder):]:
            m = NEW_JOURNAL.match(path[len(folder):])
            if m:
                found.add(m.group(1))
    return found


BRANCH_LINE = re.compile(r"^브랜치:\s*`?([^`\s]+)`?\s*$")


def journal_branch(path):
    """일지의 첫 `## 스텝`의 앞에 있는 `브랜치:` 줄의 이름을 준다. 없으면 None이다."""
    for line in read(path).splitlines():
        if line.startswith("## 스텝"):
            return None
        m = BRANCH_LINE.match(line)
        if m:
            return m.group(1)
    return None


def slice_from_branch_lines(docs):
    """문서 저장소에는 슬라이스의 브랜치가 없다. 그래서 일지의 `브랜치:` 줄에서 찾는다 (Spec 05의 목표 52)."""
    branch = git("branch", "--show-current").stdout.strip()
    if not branch:
        return inconclusive("slice", "브랜치가 없다 (detached HEAD). 사용자에게 슬라이스를 묻는다")
    default = git("symbolic-ref", "--short", DEFAULT_BRANCH).stdout.strip()
    if default == f"origin/{branch}":
        return inconclusive("slice", f"지금의 브랜치 {branch}가 기본 가지다. 사용자에게 슬라이스를 묻는다")
    slices = set()
    for path in Path(docs, "journal").glob("*.md"):
        m = NEW_JOURNAL.match(path.name)
        if m and journal_branch(path) == branch:
            slices.add(m.group(1))
    if len(slices) == 1:
        print(slices.pop())
        return PASS
    listed = ", ".join(sorted(slices)) if slices else "없음"
    return inconclusive("slice", f"`브랜치: {branch}`가 있는 일지의 슬라이스가 {len(slices)}개다 ({listed}). 사용자에게 슬라이스를 묻는다")


def cmd_slice(args):
    if git("rev-parse", "--verify", "--quiet", DEFAULT_BRANCH).returncode != 0:
        return inconclusive("slice", "기본 가지를 모른다: origin/HEAD가 없다. 사용자에게 슬라이스를 묻는다")
    if docs_repo(args.docs):
        return slice_from_branch_lines(args.docs)
    base = git("merge-base", "HEAD", DEFAULT_BRANCH)
    if base.returncode != 0:
        return inconclusive("slice", "HEAD와 origin/HEAD의 merge base가 없다. 사용자에게 슬라이스를 묻는다")
    committed = git("diff", "--name-only", "--diff-filter=ACMR", base.stdout.strip(), "HEAD", "--", f"{args.docs}/journal/")
    status = git("status", "--porcelain", "--untracked-files=all", "--", f"{args.docs}/journal/")
    paths = committed.stdout.splitlines()
    paths += changed_paths(status)
    slices = sorted(journal_slices(paths, args.docs))
    if len(slices) == 1:
        print(slices[0])
        return PASS
    listed = ", ".join(slices) if slices else "없음"
    return inconclusive("slice", f"이 브랜치의 일지의 슬라이스가 {len(slices)}개다 ({listed}). 사용자에게 슬라이스를 묻는다")


# ------------------------------------------------------------ workspace

SETTING = "tstack.docsRepo"
DOC_FOLDERS = ("brainstorming", "spec", "domain", "adr", "plan", "journal", "review", "explain")


def git_dir(flag, cwd="."):
    """`--git-dir`이나 `--git-common-dir`의 실제 경로를 준다. git 저장소가 아니면 None이다."""
    out = git("-C", str(cwd), "rev-parse", flag)
    return os.path.realpath(os.path.join(str(cwd), out.stdout.rstrip("\n"))) if out.returncode == 0 else None


def docs_setting():
    """설정의 값과 쓸 수 없는 이유를 준다. 값이 없거나 비었으면 (None, None)이다 (ADR-0009 규칙 1)."""
    out = git("config", "--type=path", "--get", SETTING)
    if out.returncode not in (0, 1):
        return None, out.stderr.strip()
    value = out.stdout.rstrip("\n")
    if not value:
        return None, None
    if not os.path.isabs(value):
        return None, f"값이 `/`에서 시작하는 경로가 아니다: {value}"
    top = git("-C", value, "rev-parse", "--show-toplevel") if os.path.isdir(value) else None
    if top is None or top.returncode != 0 or not os.path.samefile(top.stdout.rstrip("\n"), value):
        return None, f"값이 git 저장소의 뿌리가 아니다: {value}"
    return value, None


def link_problem(link, target):
    """`docs/<폴더>`가 맞는 링크가 아닌 이유를 준다. 맞으면 None이다."""
    if not os.path.lexists(link):
        return "없다. `workspace --link`가 만든다"
    if not os.path.islink(link):
        kind = "진짜 폴더다" if os.path.isdir(link) else "파일이다"
        return f"{kind}. 문서를 취합하거나 이 저장소에서 설정을 끈다"
    if os.path.isdir(target) and os.path.isdir(link) and os.path.samefile(link, target):
        return None
    if os.path.realpath(link) == os.path.realpath(target):
        return "문서 저장소에 그 폴더가 없다. `workspace --link`가 만든다"
    return f"다른 곳으로 가는 링크다: {os.readlink(link)}. 사용자가 지운 뒤에 `workspace --link`를 돌린다"


def make_links(top, store):
    """없는 링크와 문서 저장소의 없는 폴더를 만든다. 있는 것은 바꾸지 않는다 (ADR-0009 규칙 5)."""
    exclude = os.path.join(git_dir("--git-common-dir", top), "info", "exclude")
    text = read(exclude) if os.path.exists(exclude) else ""
    wanted = [line for f in DOC_FOLDERS for line in (f"/docs/{f}", f"!/docs/{f}/")]
    missing = [line for line in wanted if line not in text.splitlines()]
    if missing:
        os.makedirs(os.path.dirname(exclude), exist_ok=True)
        with open(exclude, "a", encoding="utf-8") as out:
            out.write(("\n" if text and not text.endswith("\n") else "") + "\n".join(missing) + "\n")
    os.makedirs(os.path.join(top, "docs"), exist_ok=True)
    for folder in DOC_FOLDERS:
        link, target = os.path.join(top, "docs", folder), os.path.join(store, folder)
        absent = not os.path.lexists(link)
        if not os.path.lexists(target) and (absent or os.path.realpath(link) == os.path.realpath(target)):
            os.mkdir(target)
        if absent:
            os.symlink(target, link)


def cmd_workspace(args):
    store, why = docs_setting()
    if why:
        return inconclusive("workspace", f"git의 설정 {SETTING}를 쓸 수 없다. {why}")
    if store is None or git_dir("--git-common-dir", store) == git_dir("--git-common-dir"):
        return report("workspace", [], f"설정 {SETTING}가 꺼졌다. 문서는 이 저장소의 docs/에 있다")
    top = git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return inconclusive("workspace", "git 저장소의 작업 트리가 아니다")
    top = top.stdout.rstrip("\n")
    docs = os.path.join(top, "docs")
    problems = []
    if not args.docs_only and git_dir("--git-dir") == git_dir("--git-common-dir"):
        problems.append("원래의 작업 트리다. 작업의 브랜치로 worktree를 만들고 그 안에서 일한다")
    if os.path.islink(docs) or (os.path.lexists(docs) and not os.path.isdir(docs)):
        problems.append("docs가 폴더가 아니다. 사용자가 치운 뒤에 `workspace --link`를 돌린다")
    else:
        if args.link:
            try:
                make_links(top, store)
            except OSError as error:
                problems.append(f"링크를 만들지 못했다: {error}")
        for folder in DOC_FOLDERS:
            link = os.path.join(docs, folder)
            problem = link_problem(link, os.path.join(store, folder))
            if not problem and args.link and git("-C", top, "check-ignore", "-q", f"docs/{folder}").returncode != 0:
                problem = "git이 링크를 무시하지 않는다. 저장소의 .gitignore를 본다"
            if problem:
                problems.append(f"docs/{folder}: {problem}")
    return report("workspace", problems, f"문서 저장소 {store}")


# ----------------------------------------------------------------- self

REF = re.compile(r"`((?:playbooks|principles|references|scripts)/[A-Za-z0-9_.\-]+)`")


def cmd_self(args):
    root = Path(__file__).resolve().parent.parent
    router = root / "SKILL.md"
    problems = []
    router_text = read(router)
    indexed = set(REF.findall(router_text))
    for kind in ("playbooks", "principles"):
        on_disk = {f"{kind}/{f.name}" for f in (root / kind).glob("*.md")}
        in_index = {r for r in indexed if r.startswith(kind + "/")}
        problems += [f"색인에 없다: {r}" for r in sorted(on_disk - in_index)]
        problems += [f"파일이 없다: {r}" for r in sorted(in_index - on_disk)]
    if len(router_text.splitlines()) > 150:
        problems.append("라우터가 150줄을 넘는다. 본문을 별도의 파일로 옮긴다")
    for f in sorted(root.rglob("*.md")):
        base = f.parent if f.parent.name in ("playbooks", "principles", "references") else None
        for ref in REF.findall(read(f)):
            if not (root / ref).exists():
                problems.append(f"{f.relative_to(root)}가 없는 파일을 가리킨다: {ref}")
        if base is None:
            continue
        lines = [line for line in read(f).splitlines() if line.strip()]
        rel = f.relative_to(root)
        if base.name == "playbooks":
            if not lines[0].startswith("### "):
                problems.append(f"{rel} 첫 줄이 `### 이름`이 아니다")
            if not lines[1].startswith("**당신은"):
                problems.append(f"{rel} 둘째 줄이 소유의 문장(`**당신은 …`)이 아니다")
            if not lines[-1].startswith("**보고:**"):
                problems.append(f"{rel} 마지막 줄이 `**보고:**`가 아니다")
            steps = [line for line in lines if re.match(r"^\d+\. ", line)]
            if len(steps) < 3:
                problems.append(f"{rel} 번호가 있는 단계가 3개보다 적다")
            if len(lines) > 25:
                problems.append(f"{rel} 비어 있지 않은 줄이 {len(lines)}개다. 25개 이하로 줄인다")
            if f.name not in ("wrap-up.md",) and not any("wrap-up.md" in s for s in steps):
                problems.append(f"{rel} 마무리(`wrap-up.md`)를 부르는 단계가 없다")
        if base.name == "principles":
            for mark in ("**왜:**", "**방법:**", "**쓴 흔적:**"):
                if not any(line.startswith(mark) for line in lines):
                    problems.append(f"{rel} `{mark}`가 없다")
    n_pb = len(list((root / "playbooks").glob("*.md")))
    n_pr = len(list((root / "principles").glob("*.md")))
    return report("self", problems, f"playbook {n_pb}개, principle {n_pr}개, 라우터 {len(router_text.splitlines())}줄")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trace")
    t.add_argument("--docs", default="docs")
    t.add_argument("--tests", nargs="+", action="extend", help="테스트의 폴더. 여러 개를 준다. 주지 않으면 src/test다")
    t.add_argument("--no-tests", action="store_true")
    t.add_argument("--slice", help="이 슬라이스의 spec, plan, 링크한 domain만 본다. 예: 05-docs-repository")
    t.set_defaults(fn=cmd_trace)
    k = sub.add_parser("keywords")
    k.add_argument("files", nargs="*")
    k.add_argument("--docs", default="docs")
    k.add_argument("--slice", help="이 슬라이스의 spec과 링크한 domain, ADR만 본다. 예: 05-docs-repository")
    k.set_defaults(fn=cmd_keywords)
    j = sub.add_parser("journal")
    j.add_argument("--docs", default="docs")
    j.add_argument("--date")
    j.add_argument("--slice", help="세션의 슬라이스의 식별자. 예: 03-journal-by-slice")
    j.set_defaults(fn=cmd_journal)
    sl = sub.add_parser("slice")
    sl.add_argument("--docs", default="docs")
    sl.set_defaults(fn=cmd_slice)
    w = sub.add_parser("workspace")
    w.add_argument("--docs-only", action="store_true", help="링크만 본다. 코드를 바꾸지 않는 스텝에 쓴다")
    w.add_argument("--link", action="store_true", help="없는 링크를 만든 뒤에 검사한다")
    w.set_defaults(fn=cmd_workspace)
    s = sub.add_parser("self")
    s.set_defaults(fn=cmd_self)
    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
