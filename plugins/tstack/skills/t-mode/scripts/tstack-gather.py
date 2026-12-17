#!/usr/bin/env python3
"""나뉜 tstack 문서를 문서 저장소의 한 벌로 취합한다 (ADR-0010).

  plan   원천을 읽고 이관표의 초안을 만든다. 문서 저장소와 원천에는 쓰지 않는다
  apply  이관표대로 문서를 복사하고 참조를 고친다. 이름과 대상을 스스로 정하지 않는다

이관표는 JSON 파일이다. 사람과 AI가 고친다.
  files       원천의 문서(from)와 새 이름(to). 줄을 지우면 그 문서는 옮기지 않는다
  references  고칠 참조. status가 unresolved이면 apply가 실패한다.
              others는 다른 후보다. target에 문서를 적고 resolved로 바꾸거나, 그대로 두려면 keep으로 바꾼다
  split       원천 2개 이상에 있는 티켓
  outside_links  문서의 밖으로 가는 링크. 고치지 않는다. 옮긴 뒤에 열리지 않는 경우가 있다

끝의 코드: 0은 통과, 1은 실패(아무것도 쓰지 않았다), 2는 할 수 없음(미확정).
표준 라이브러리와 git만 쓴다.
"""
import argparse
import datetime
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

PASS, FAIL, INCONCLUSIVE = 0, 1, 2
FOLDERS = ("brainstorming", "spec", "domain", "adr", "plan", "journal", "review", "explain")
SINGLE = ("domain", "adr")  # 슬라이스의 번호를 따르지 않는 문서
DATE = r"20\d\d-[01]\d-[0-3]\d"
NUMBERED = re.compile(r"^(\d{2,})-(.+)$")
DATED = re.compile(r"^(" + DATE + r")(?:-(\d{2,}-.+))?$")
OWN, TITLE, LABEL = "같은 원천의 번호", "문서의 제목", "링크의 대상"
RESOLVED, SUSPICIOUS, UNRESOLVED, KEEP = "resolved", "suspicious", "unresolved", "keep"


class Stop(Exception):
    """일을 하지 못하는 이유. 끝의 코드가 함께 있다."""

    def __init__(self, code, *why):
        super().__init__("\n".join(why))
        self.code = code


# ------------------------------------------------------------- 원천의 문서

class Doc:
    """원천의 문서 하나."""

    def __init__(self, source, rel, path):
        self.source, self.rel, self.path = source, rel, path
        self.key = f"{source}/{rel}"
        self.kind = rel.split("/", 1)[0]
        self.data = path.read_bytes()
        try:
            self.text = self.data.decode("utf-8") if b"\0" not in self.data else None
        except UnicodeDecodeError:
            self.text = None
        name = posixpath.basename(rel)
        self.stem, self.suffix = posixpath.splitext(name)
        self.day = self.number = self.rest = None
        if rel.count("/") == 1:
            dated = DATED.match(self.stem) if self.kind == "journal" else None
            numbered = NUMBERED.match((dated.group(2) or "") if dated else self.stem)
            self.day = dated.group(1) if dated else None
            if numbered:
                self.number, self.rest = int(numbered.group(1)), numbered.group(2)
        self.slice = None
        self.to = None

    @property
    def plain(self):
        """날짜를 뺀 이름. 슬라이스의 문서이면 슬라이스의 식별자다."""
        return self.stem[len(self.day) + 1:] if self.day else self.stem

    def started(self):
        """문서의 시작한 날짜: 일지의 이름, 머리의 날짜, git에 더한 날짜, 글의 날짜의 순서다. 모르면 None이다."""
        if self.day:
            return self.day
        text = self.text or ""
        head = re.findall(DATE, text.split("\n## ", 1)[0])
        if head:
            return min(head)
        log = git(self.path.parent, "log", "--diff-filter=A", "--format=%as", "--", self.path.name)
        found = log.stdout.split() if log.returncode == 0 else []
        return min(found or re.findall(DATE, text) or [None])


def git(folder, *a):
    return subprocess.run(["git", "-C", str(folder), *a], capture_output=True, text=True)


def read_source(name, root, store):
    """원천의 폴더에서 문서를 읽는다. 문서 저장소의 폴더로 가는 링크는 이미 모인 문서다. 세지 않는다."""
    docs = []
    shared = {os.path.realpath(store / f) for f in FOLDERS}
    for folder in FOLDERS:
        top = root / folder
        if not top.is_dir() or os.path.realpath(top) in shared:
            continue
        for path in sorted(top.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and not any(part.startswith(".") for part in rel.split("/")):
                docs.append(Doc(name, rel, path))
    return docs


# ------------------------------------------------------ 슬라이스와 새 이름

class Slice:
    def __init__(self, source, docs):
        self.source, self.docs = source, docs
        self.tickets, self.number = [], None

    def add_tickets(self, upper):
        """파일 이름의 티켓과 머리의 `- 티켓:` 줄의 첫 티켓을 모은다."""
        found = []
        for doc in self.docs:
            found.append(ticket_of(doc.rest, upper))
            head = re.search(r"(?m)^- 티켓\s*:.*?\b([A-Z][A-Z0-9_]*-\d+)\b", (doc.text or "").split("\n## ", 1)[0])
            found.append(head.group(1).lower().replace("_", "-") if head else None)
        self.tickets = list(dict.fromkeys(t for t in found if t))

    @property
    def rest(self):
        """이름의 뒤쪽. 브레인스토밍의 이름이 슬라이스의 식별자다 (ADR-0007 규칙 2)."""
        order = sorted(self.docs, key=lambda d: (d.kind != "brainstorming", -len(d.rest)))
        return order[0].rest

    @property
    def old(self):
        order = sorted(self.docs, key=lambda d: (d.kind != "brainstorming", -len(d.rest)))
        return f"{self.source}/{order[0].plain}"


def ticket_of(rest, upper):
    """이름의 앞의 티켓을 준다. 대문자의 티켓이 글에 있을 때만 티켓이다. `phase-2-x`를 티켓으로 읽지 않는다."""
    m = re.match(r"((?:[a-z][a-z0-9]*-)+?\d+)(?:-|$)", rest)
    return m.group(1) if m and m.group(1).upper().replace("_", "-") in upper else None


def core_of(doc, upper):
    ticket = ticket_of(doc.rest, upper)
    return (doc.rest[len(ticket) + 1:] if ticket else doc.rest) or doc.rest


def make_slices(source, docs, upper):
    """식별자가 같은 문서를 묶는다. 번호나 티켓의 있음만 다른 묶음은, 겹치는 종류의 문서가 없으면 합친다."""
    groups = {}
    for doc in docs:
        if doc.number is not None and doc.kind not in SINGLE:
            groups.setdefault(doc.plain, []).append(doc)
    done = []
    for members in groups.values():
        core, ticket = core_of(members[0], upper), ticket_of(members[0].rest, upper)
        kinds = {d.kind for d in members} - {"journal", "review", "explain"}
        for other in done:
            o = other.docs[0]
            o_ticket = next((t for t in (ticket_of(d.rest, upper) for d in other.docs) if t), None)
            if (core_of(o, upper) == core and not (ticket and o_ticket and ticket != o_ticket)
                    and not kinds & {d.kind for d in other.docs}):
                other.docs += members
                break
        else:
            done.append(Slice(source, list(members)))
    for s in done:
        s.add_tickets(upper)
        for doc in s.docs:
            doc.slice = s
    return done


def used_numbers(store):
    """문서 저장소가 이미 쓴 번호를 준다: 슬라이스, domain, adr."""
    used = {"slice": set(), "domain": set(), "adr": set()}
    for folder in FOLDERS:
        for path in (store / folder).glob("*"):
            dated = DATED.match(path.stem) if folder == "journal" else None
            m = NUMBERED.match((dated.group(2) or "") if dated else path.stem)
            if m:
                used[folder if folder in SINGLE else "slice"].add(int(m.group(1)))
    return used


def name_files(docs, slices, store, given):
    """새 이름을 정한다. 번호는 문서 저장소의 가장 큰 번호의 다음부터, 시작한 날짜의 순서다 (AC-66.2)."""
    used = used_numbers(store)
    late = "9999"
    started = {d.key: given.get(d.key) or d.started() for d in docs}
    place = {d.key: i for i, d in enumerate(docs)}
    nexts = {k: max(v, default=0) + 1 for k, v in used.items()}

    def first(s):
        return min((started[d.key] for d in s.docs if started[d.key]), default=late)

    for s in sorted(slices, key=lambda s: (first(s), min(place[d.key] for d in s.docs))):
        s.number, nexts["slice"] = nexts["slice"], nexts["slice"] + 1
        for doc in s.docs:
            day = f"{doc.day}-" if doc.day else ""
            doc.to = f"{doc.kind}/{day}{s.number:02d}-{s.rest}{doc.suffix}"
    for kind, width in (("domain", 2), ("adr", 4)):
        singles = [d for d in docs if d.kind == kind and d.number is not None]
        for doc in sorted(singles, key=lambda d: (started[d.key] or late, place[d.key])):
            doc.to = f"{kind}/{nexts[kind]:0{width}d}-{doc.rest}{doc.suffix}"
            nexts[kind] += 1
    taken = {d.to for d in docs if d.to}
    for doc in docs:
        if doc.to:
            continue
        folder, name = posixpath.split(doc.rel)
        stem, suffix = posixpath.splitext(name)
        doc.to = doc.rel
        if doc.day:  # 날짜만 있는 옛 일지 (AC-66.8)
            doc.to = f"{folder}/{doc.day}-{doc.source}{suffix}"
        elif doc.to in taken or os.path.lexists(store / doc.to) or sum(d.rel == doc.rel for d in docs) > 1:
            doc.to = f"{folder}/{stem}-{doc.source}{suffix}"
        taken.add(doc.to)
    return started


# ------------------------------------------------------------------ 참조

KINDS = {
    "adr": "ADR", "spec": "spec", "스펙": "spec", "plan": "plan", "brainstorming": "brainstorming",
    "브레인스토밍": "brainstorming", "domain": "domain", "도메인": "domain",
}
WORD = r"(?<![A-Za-z0-9_가-힣-])(?P<word>ADR|Spec|스펙|Plan|Brainstorming|브레인스토밍|Domain|도메인)"
MORE = r"\s*(?:,|·|/|~|–|와|과|및)\s*"
UNIT = r"(?!\s*(?:개|건|종|장|줄|행|번|명|곳|회|차|%|절|년|월|일(?!지)|시|분|초))"
ADR_REF = re.compile(r"(?<![A-Za-z0-9_가-힣-])(?P<word>ADR)[- ]?(?P<first>\d{4})(?![\d])(?P<more>(?:" + MORE + r"\d{4}(?![\d-]))*)", re.I)
DOC_REF = re.compile(WORD.replace("ADR|", "") + r"[ ]?(?P<first>\d{2,3})(?![\d])(?!-\d|[.:]\d)" + UNIT
                     + r"(?P<more>(?:" + MORE + r"\d{2,3}(?![\d-]|[.:]\d)" + UNIT + r")*)", re.I)
BEFORE = re.compile(WORD + r"\s*[·,/]\s*$", re.I)
LINK = re.compile(r"(?:\[(?P<label>[^\[\]]*)\])\((?P<href>[^()\s#]+)(?:#[^()\s]*)?\)|(?:href|src)=\"(?P<attr>[^\"#]+)")
URL = re.compile(r"[a-z][a-z0-9+.-]*://[^\s)>\"`]+", re.I)
CODE = re.compile(r"`[^`]*`")
PATH_REF = re.compile(r"(?<![A-Za-z0-9_-])(?P<word>" + "|".join(f for f in FOLDERS if f != "journal") + r")/(?P<first>\d{2,4})(?![A-Za-z0-9_])(?!-[A-Za-z0-9])")
BARE_ADR = re.compile(r"(?<![A-Za-z0-9_.:#/-])0\d{3}(?![A-Za-z0-9_:/])(?!-[A-Za-z0-9])(?!\.\d)")
SHORT_ADR = re.compile(r"(?<![A-Za-z0-9_가-힣-])ADR[- ](?P<n>\d{2})(?![\d.])" + UNIT)
SLICE_REF = re.compile(
    r"(?:(?<![가-힣])슬라이스|(?<![A-Za-z0-9_-])slice) ?`?(?P<a>\d{2,3})(?![\d.-])" + UNIT  # `슬라이스 01`
    + r"|(?<!스텝 )(?<!작업 )(?<!목표 )(?<![A-Za-z0-9_.:#/~-])(?P<b>\d{2,3})(?=의? [A-Z]\d)", re.I  # `01의 D7`
)
BARE_TITLE = re.compile(r"# (\d{2,3})\. ")
JOURNAL_DAY = re.compile(r"(?:일지\s*`?(?P<a>" + DATE + r")(?!-?[A-Za-z0-9_]))|(?:(?<![\w-])(?P<b>" + DATE + r")(?=의? 스텝))|(?:(?<![A-Za-z0-9_-])(?P<c>" + DATE + r")(?=\.md))")


class Finder:
    """문서의 글에서 참조를 찾고 대상을 푼다. ADR-0010의 "참조를 푸는 순서"를 따른다."""

    def __init__(self, docs, started, aliases, strangers=()):
        self.docs, self.started = docs, started
        self.by_key = {d.key: d for d in docs}
        self.by_path = {os.path.realpath(d.path): d for d in docs}
        self.numbers, self.names, self.days = {}, {}, {}
        for d in docs:
            if d.number is not None:
                self.numbers.setdefault((d.source, d.kind, d.number), []).append(d)
                self.names.setdefault(d.plain, []).append(d)
            elif d.day:
                self.days[d.source, d.day] = d
        self.strangers = [(w, re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(w) + r"(?![A-Za-z0-9_-])", re.I)) for w in strangers]
        self.words = []  # (원천, 이름이나 별칭의 정규식)
        for source, names in aliases.items():
            for name in names:
                self.words.append((source, re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])", re.I)))
        counted = [w.pattern for _, w in self.words]
        self.vague = [w for _, w in self.words if counted.count(w.pattern) > 1]  # `그쪽`처럼 여러 원천을 부르는 말
        self.short = [  # `ML 05`처럼 원천의 이름과 번호만 쓴 참조
            (source, re.compile(word.pattern + r"(?: ?레포)?(?:의)? (?P<n>\d{2,3})(?![\d])(?!-\d|[.:]\d)" + UNIT, re.I)) for source, word in self.words
        ]
        stems = sorted(self.names, key=len, reverse=True)
        self.stem = re.compile(
            r"(?<![A-Za-z0-9_-])(?P<folder>(?:" + "|".join(FOLDERS) + r")/)?(?P<day>" + DATE + r"-)?(?P<stem>" + "|".join(map(re.escape, stems)) + r")(?![A-Za-z0-9_-])"
        ) if stems else None
        self.linked = {}  # 슬라이스나 문서 → 링크한 문서
        for d in docs:
            for line in (d.text or "").split("\n"):
                for m in LINK.finditer(line):
                    to = self.at(d, m.group("href") or m.group("attr"))
                    if to:
                        self.linked.setdefault(id(d.slice or d), set()).add(to.key)

    def at(self, doc, href):
        """링크의 경로가 가리키는 원천의 문서를 준다."""
        if URL.match(href) or href.startswith(("/", "mailto:")):
            return None
        return self.by_path.get(os.path.realpath(doc.path.parent / unquote(href)))

    def named(self, doc, line, start, end):
        """가까이에 적힌 다른 원천을 준다. 앞의 60글자는 가까운 것부터, 뒤는 30글자까지 본다."""
        before, after = line[max(0, start - 60):start], line[end:end + 30]
        front = [(max(m.start() for m in w.finditer(before)), s) for s, w in self.words if w.search(before)]
        back = [s for s, w in self.words if w.search(after)]
        order = [s for _, s in sorted(front, reverse=True)]
        return [s for s in dict.fromkeys(order) if s != doc.source], [s for s in back if s != doc.source]

    def solve(self, doc, kind, number, line, start, end):
        """번호로 쓴 참조의 (대상, 상태, 이유, 다른 후보)를 준다."""
        own = self.numbers.get((doc.source, kind, number), [])
        front, back = self.named(doc, line, start, end)
        if len(own) == 1:
            others = [s for s in front + back if self.numbers.get((s, kind, number))]
            if others:
                rest = [d for s in dict.fromkeys(others) for d in self.numbers[s, kind, number]]
                return own[0], SUSPICIOUS, f"같은 원천의 번호. 가까이에 다른 원천의 이름이 있다: {', '.join(dict.fromkeys(others))}", rest
            return own[0], RESOLVED, OWN, []
        if doc.slice and len(own) > 1:
            same = [d for d in own if d.slice is doc.slice]
            if len(same) == 1:
                return same[0], RESOLVED, "같은 슬라이스", []
        for source in front:
            there = self.numbers.get((source, kind, number), [])
            if len(there) == 1:
                rest = list(own)
                if any(w.search(line[max(0, start - 60):start]) for w in self.vague):
                    rest += [d for s in front if s != source for d in self.numbers.get((s, kind, number), [])]
                return there[0], SUSPICIOUS if rest else RESOLVED, f"앞에 적힌 원천: {source}", rest
        many = own or [d for (_, k, n), ds in self.numbers.items() if (k, n) == (kind, number) for d in ds]
        links = self.linked.get(id(doc.slice or doc), set())
        tickets = set(doc.slice.tickets) if doc.slice else set()
        when = self.started.get(doc.key)
        steps = [
            ("슬라이스가 링크한 문서", lambda d: d.key in links),
            ("같은 티켓", lambda d: bool(d.slice and tickets & set(d.slice.tickets))),
        ]
        if own:  # 다른 원천의 문서를 날짜만으로 고르지 않는다
            steps.append(("먼저 시작한 문서", lambda d: bool(when and self.started[d.key] and self.started[d.key] <= when)))
        for why, keep in steps:
            left = [d for d in many if keep(d)]
            if len(left) == 1:
                return left[0], RESOLVED, why, []
        return None, UNRESOLVED, f"후보가 {len(many)}개다", many

    def solve_name(self, doc, stem, folder, dated):
        """식별자나 파일 이름의 (대상, 상태, 이유, 다른 후보)를 준다. 날짜가 앞에 있으면 일지의 이름이다."""
        found = self.names[stem]
        pool = [d for d in found if d.source == doc.source] or found
        if folder:
            pool = [d for d in pool if d.kind == folder] or pool
            single = folder in SINGLE
        else:
            single = not dated and not any(d.slice for d in pool)
        pool = [d for d in pool if (d.kind in SINGLE) == single] or pool
        ends = {d.to if d.kind in SINGLE else id(d.slice) for d in pool}
        if len(ends) != 1:
            return None, UNRESOLVED, f"이름이 같은 문서가 {len(ends)}개다", pool
        others = [d for d in found if d.source == doc.source and (d.kind in SINGLE) != single]
        if others and not folder and not dated:
            return pool[0], SUSPICIOUS, f"같은 이름의 {others[0].kind}이 있다", others
        return pool[0], RESOLVED, "이름", []

    def scan(self, doc):
        """문서 하나의 참조와, 문서의 밖으로 가는 링크를 준다."""
        refs, outside = [], []
        titled = False
        for no, line in enumerate((doc.text or "").split("\n"), 1):
            begin = len(refs)
            taken = [m.span() for m in URL.finditer(line)]
            codes = [m.span() for m in CODE.finditer(line)]

            def free(a, b):
                return all(b <= x or y <= a for x, y in taken)

            def add(a, b, form, target, status, why, others=()):
                if not free(a, b):
                    return
                taken.append((a, b))
                refs.append({
                    "file": doc.key, "line": no, "col": a + 1, "text": line[a:b], "form": form, "status": status,
                    "target": target.key if target else None, "why": why, "others": [d.key for d in others],
                    "context": line[max(0, a - 40):b + 30].strip(),
                })

            for m in LINK.finditer(line):
                group = "href" if m.group("href") else "attr"
                a, b = m.span(group)
                target = self.at(doc, m.group(group))
                in_code = any(x <= m.start() and m.end() <= y for x, y in codes)
                if not target:
                    if free(a, b) and not in_code and not m.group(group).startswith(("mailto:", "data:")):
                        outside.append({"file": doc.key, "line": no, "text": m.group(group)})
                        taken.append((a, b))
                    continue
                add(a, b, "link", target, RESOLVED, "링크")
                if group == "href":
                    self.label(line, m.start("label"), m.end("label"), target, add)
            if not titled and line.startswith("# "):
                titled = True
                m = ADR_REF.match(line, 2) or DOC_REF.match(line, 2)
                if m and kind_of(m) == doc.kind and int(m.group("first")) == doc.number:
                    add(*m.span("first"), "number", doc, RESOLVED, TITLE)
                m = BARE_TITLE.match(line)
                if m and doc.kind == "brainstorming" and int(m.group(1)) == doc.number:
                    add(*m.span(1), "number", doc, RESOLVED, TITLE)
            for m in self.stem.finditer(line) if self.stem else ():
                add(*m.span("stem"), "name", *self.solve_name(doc, m.group("stem"), (m.group("folder") or "").rstrip("/"), bool(m.group("day"))))
            for rx in (ADR_REF, DOC_REF):
                for m in rx.finditer(line):
                    self.numbers_at(doc, line, m, add)
            for m in JOURNAL_DAY.finditer(line):
                self.day_at(doc, line, m, add)
            for m in PATH_REF.finditer(line):
                add(*m.span("first"), "number", *self.solve(doc, m.group("word"), int(m.group("first")), line, *m.span()))
            for source, rx in self.short:
                for m in rx.finditer(line):
                    self.slice_at(source, int(m.group("n")), *m.span("n"), add)
            for m in SLICE_REF.finditer(line):
                self.slice_at(doc.source, int(m.group(m.lastgroup)), *m.span(m.lastgroup), add)
            for m in SHORT_ADR.finditer(line):
                target, _, why, others = self.solve(doc, "adr", int(m.group("n")), line, *m.span())
                if target:
                    add(*m.span("n"), "number", target, SUSPICIOUS, "두 자리로 쓴 ADR의 번호. " + why, others)
            if re.search(r"\bADR\b|\badr/", line):
                for m in BARE_ADR.finditer(line):
                    if free(*m.span()):
                        target, status, why, others = self.solve(doc, "adr", int(m.group()), line, *m.span())
                        if target:
                            add(*m.span(), "number", target, SUSPICIOUS, "낱말이 없는 번호. " + why, others)
            here = refs[begin:]
            near = [r["target"] for r in here if r["target"]] + [o for r in here if r["status"] == SUSPICIOUS for o in r["others"]]
            away = sorted({key.split("/", 1)[0] for key in near} - {doc.source})
            for ref in here if away else ():
                if ref["why"] == OWN:  # 다른 원천의 문서를 나열한 줄일 수 있다
                    number = self.by_key[ref["target"]]
                    there = [d.key for s in away for d in self.numbers.get((s, number.kind, number.number), [])]
                    if there:
                        ref.update(status=SUSPICIOUS, why=f"{OWN}. 같은 줄의 다른 참조가 다른 원천일 수 있다: {', '.join(away)}", others=there)
            for word, rx in self.strangers:
                at = rx.search(line)
                for ref in here if at else ():
                    if ref["form"] != "link" and ref["status"] == RESOLVED and ref["why"] not in (TITLE, LABEL) and ref["col"] > at.end():
                        ref.update(status=SUSPICIOUS, why=f"{ref['why']}. 앞에 원천이 아닌 이름이 있다: {word}")
        return refs, outside

    def slice_at(self, source, number, a, b, add):
        """종류의 낱말이 없는 번호를 슬라이스의 번호로 읽는다. 대상은 브레인스토밍이 먼저다."""
        found = [d for (s, _, n), ds in self.numbers.items() if (s, n) == (source, number) for d in ds if d.slice]
        slices = {}
        for d in sorted(found, key=lambda d: d.kind != "brainstorming"):
            slices.setdefault(id(d.slice), d)
        if slices:
            ends = list(slices.values())
            add(a, b, "number", ends[0], SUSPICIOUS, "종류가 없는 번호. 슬라이스의 번호로 읽었다", ends[1:])

    @staticmethod
    def label(line, start, end, target, add):
        """링크의 글의 번호와 이름은 링크의 대상을 따른다."""
        text = line[start:end]
        if target.number is not None:
            width = 4 if target.kind == "adr" else 2
            for m in re.finditer(r"(?<![\w.-])(?:(?P<word>[A-Za-z가-힣]+)[- ]?)?(?P<n>\d{%d,})(?![\d.-])" % width, text):
                if int(m.group("n")) != target.number:
                    continue
                word = KINDS.get((m.group("word") or "").lower())
                if (word or "").lower() == target.kind or text.strip() == m.group("n"):
                    add(start + m.start("n"), start + m.end("n"), "number", target, RESOLVED, LABEL)
        elif target.day:
            for m in re.finditer(r"(?<![\w-])" + target.day + r"(?![\w-])", text):
                add(start + m.start(), start + m.end(), "name", target, RESOLVED, LABEL)

    def numbers_at(self, doc, line, m, add):
        """낱말과 번호, 그리고 이어 적은 번호를 더한다."""
        kind = kind_of(m)
        spans = [m.span("first")] + [(m.start("more") + x.start(), m.start("more") + x.end()) for x in re.finditer(r"\d+", m.group("more"))]
        found = [(a, b) + self.solve(doc, kind, int(line[a:b]), line, *m.span()) for a, b in spans]
        shared = BEFORE.search(line[:m.start("word")])
        for i, (a, b, target, status, why, others) in enumerate(found):
            if status == RESOLVED and shared and KINDS[shared.group("word").lower()].lower() != kind:
                status, why = SUSPICIOUS, f"앞의 낱말({shared.group('word')})도 이 번호를 쓴다. 번호가 달라지면 글을 고친다"
            for j in (i - 1, i):  # 범위의 사이에 다른 문서가 끼는가
                if 0 <= j < len(found) - 1 and re.search(r"[~–]", line[found[j][1]:found[j + 1][0]]):
                    low, high = found[j], found[j + 1]
                    if low[2] and high[2] and new_number(high[2]) - new_number(low[2]) != int(line[high[0]:high[1]]) - int(line[low[0]:low[1]]):
                        status, why = SUSPICIOUS, "범위의 번호가 이어지지 않는다. 하나씩 적는다"
            add(a, b, "number", target, status, why, others)

    def day_at(self, doc, line, m, add):
        """날짜로 쓴 옛 일지의 참조를 더한다. 그 날짜의 옛 일지가 없으면 참조가 아니다. 이름이 바뀌지 않았다."""
        a, b = m.span(m.lastgroup)
        day = line[a:b]
        front, _ = self.named(doc, line, m.start(), m.end())
        source = next((s for s in front if (s, day) in self.days), None)
        if source:
            add(a, b, "name", self.days[source, day], RESOLVED, f"앞에 적힌 원천: {source}")
        elif (doc.source, day) in self.days:
            both = any(d.source == doc.source and d.day == day and d.number is not None for d in self.docs)
            add(a, b, "name", self.days[doc.source, day], SUSPICIOUS if both else RESOLVED,
                "같은 날짜의 일지가 더 있다" if both else "같은 원천의 옛 일지")


def kind_of(m):
    return KINDS[m.group("word").lower()].lower()


def new_number(doc):
    m = NUMBERED.match(posixpath.basename(doc.to))
    return doc.slice.number if doc.slice else int(m.group(1))


# ------------------------------------------------------------------ plan

def pairs(values, what):
    found = []
    for value in values or []:
        name, sep, rest = value.partition("=")
        if not sep or not rest or not re.fullmatch(r"[a-z][a-z0-9-]*", name):
            raise Stop(INCONCLUSIVE, f"{what}의 모양은 <이름>=<값>이다. 이름은 소문자, 숫자, `-`다: {value}")
        found.append((name, rest))
    return found


def inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def cmd_plan(args):
    store = Path(args.to).expanduser()
    top = git(store, "rev-parse", "--show-toplevel") if store.is_dir() else None
    if top is None or top.returncode != 0 or not os.path.samefile(top.stdout.rstrip("\n"), store):
        raise Stop(INCONCLUSIVE, f"--to가 git 저장소의 뿌리가 아니다: {store}")
    roots = {}
    for name, folder in pairs(args.sources, "--from"):
        root = Path(folder).expanduser()
        if name in roots:
            raise Stop(INCONCLUSIVE, f"원천의 이름이 두 번 있다: {name}")
        if not root.is_dir():
            raise Stop(INCONCLUSIVE, f"원천의 폴더가 없다: {root}")
        if os.path.samefile(root, store):
            raise Stop(INCONCLUSIVE, f"원천이 문서 저장소와 같다: {root}")
        roots[name] = root
    aliases = {name: [name] for name in roots}
    for name, alias in pairs(args.aliases, "--alias"):
        if name not in roots:
            raise Stop(INCONCLUSIVE, f"--alias의 원천이 --from에 없다: {name}")
        aliases[name].append(alias)
    out = Path(args.out).expanduser()
    for folder in [store, *roots.values()]:
        if inside(out.parent, folder):
            raise Stop(INCONCLUSIVE, f"이관표는 문서 저장소와 원천의 밖에 쓴다: {out}")

    docs, slices, sources = [], [], {}
    for name, root in roots.items():
        mine = read_source(name, root, store)
        if not mine:
            raise Stop(INCONCLUSIVE, f"원천에 tstack의 문서가 없다: {root}")
        upper = set(re.findall(r"\b[A-Z][A-Z0-9-]*-\d+", "\n".join(d.text or "" for d in mine).replace("_", "-")))
        slices += make_slices(name, mine, upper)
        docs += mine
        kept = sum(git(d.path.parent, "ls-files", "--error-unmatch", "--", d.path.name).returncode == 0 for d in mine)
        sources[name] = {"path": os.path.realpath(root), "aliases": aliases[name], "files": len(mine), "in_git": kept}
    given = {}
    for value in args.started or []:
        key, _, day = value.rpartition("=")
        if key not in {d.key for d in docs} or not re.fullmatch(DATE, day):
            raise Stop(INCONCLUSIVE, f"--started의 모양은 <원천의 이름>/<폴더>/<파일>=YYYY-MM-DD이다. 원천에 있는 문서여야 한다: {value}")
        given[key] = day
    started = name_files(docs, slices, store, given)

    finder = Finder(docs, started, aliases, args.strangers or [])
    refs, outside = [], []
    for doc in docs:
        found, out_links = finder.scan(doc)
        refs += found
        outside += out_links
    rank = {UNRESOLVED: 0, SUSPICIOUS: 1, RESOLVED: 2}
    refs.sort(key=lambda r: rank[r["status"]])

    tickets = {}
    for s in slices:
        for t in s.tickets:
            tickets.setdefault(t, []).append(s)
    split = [
        {"ticket": t, "slices": [s.old for s in ss], "to": [f"{s.number:02d}-{s.rest}" for s in ss]}
        for t, ss in sorted(tickets.items()) if len({s.source for s in ss}) > 1
    ]
    table = {
        "version": 1, "store": os.path.realpath(store), "sources": sources,
        "files": [
            {"from": d.key, "to": d.to, "started": started[d.key], "sha256": hashlib.sha256(d.data).hexdigest()}
            for d in sorted(docs, key=lambda d: (FOLDERS.index(d.kind), d.to))
        ],
        "split": split, "outside_links": outside, "references": refs,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dump(table), encoding="utf-8")
    summary(table, out)
    return PASS


def dump(table):
    """사람이 읽는 JSON이다. 목록의 항목 하나가 한 줄이다."""
    parts = []
    for key, value in table.items():
        if isinstance(value, list) and value:
            rows = ",\n".join("    " + json.dumps(v, ensure_ascii=False) for v in value)
            parts.append(f"  {json.dumps(key)}: [\n{rows}\n  ]")
        else:
            parts.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def summary(table, out):
    refs = table["references"]
    count = {s: sum(r["status"] == s for r in refs) for s in (RESOLVED, SUSPICIOUS, UNRESOLVED)}
    print(f"이관표: {out}")
    for name, s in table["sources"].items():
        note = "" if s["in_git"] == s["files"] else f". git에 없는 문서 {s['files'] - s['in_git']}개"
        print(f"원천 {name}: 문서 {s['files']}개{note}")
    unknown = [f["from"] for f in table["files"] if not f["started"]]
    if unknown:
        print(f"시작한 날짜를 모르는 문서 {len(unknown)}개 (번호가 뒤에 온다): {', '.join(unknown)}")
    print(f"참조 {len(refs)}곳: 풀렸다 {count[RESOLVED]}, 의심스럽다 {count[SUSPICIOUS]}, 풀리지 않았다 {count[UNRESOLVED]}")
    for status, title in ((UNRESOLVED, "풀리지 않은 참조"), (SUSPICIOUS, "의심스러운 참조")):
        rows = [r for r in refs if r["status"] == status]
        if rows:
            print(f"\n{title} {len(rows)}곳")
            for r in rows:
                others = f". 다른 후보: {', '.join(r['others'])}" if r["others"] else ""
                print(f"  {r['file']}:{r['line']}: {r['text']} → {r['target'] or '?'} ({r['why']}{others}) | {r['context']}")
    if table["split"]:
        print(f"\n원천 2개 이상에 있는 티켓 {len(table['split'])}개")
        for s in table["split"]:
            print(f"  {s['ticket']}: {', '.join(s['slices'])}")
    if table["outside_links"]:
        print(f"\n문서의 밖으로 가는 링크 {len(table['outside_links'])}곳. 고치지 않는다")


# ----------------------------------------------------------------- apply

def new_text(ref, old_to, files):
    """이관표의 대상의 새 이름에서 참조의 새 글을 만든다."""
    to = files[ref["target"]]
    stem = posixpath.splitext(posixpath.basename(to))[0]
    if ref["form"] == "link":
        return posixpath.relpath(to, posixpath.dirname(old_to))
    dated = DATED.match(stem)
    plain = dated.group(2) if dated and dated.group(2) else stem
    if ref["form"] == "name":
        return plain
    number = NUMBERED.match(plain)
    return number.group(1) if number else None


def rewrite(text, refs, to, files):
    """글의 참조를 뒤에서부터 고친다. 이관표의 글과 원천의 글이 다르면 이유를 준다."""
    lines, problems = text.split("\n"), []
    for ref in sorted(refs, key=lambda r: (r["line"], r["col"]), reverse=True):
        where = f"{ref['file']}:{ref['line']}"
        a = ref["col"] - 1
        b = a + len(ref["text"])
        if ref["line"] > len(lines) or lines[ref["line"] - 1][a:b] != ref["text"]:
            problems.append(f"{where} 이관표의 글 \"{ref['text']}\"가 그 자리에 없다")
            continue
        new = new_text(ref, to, files)
        if new is None:
            problems.append(f"{where} 대상의 새 이름에 번호가 없다: {files[ref['target']]}")
            continue
        line = lines[ref["line"] - 1]
        lines[ref["line"] - 1] = line[:a] + new + line[b:]
    return "\n".join(lines), problems


def safe(to):
    parts = to.split("/")
    return len(parts) > 1 and parts[0] in FOLDERS and not any(p in ("", ".", "..") or p.startswith(".") for p in parts) and "\\" not in to


def cmd_apply(args):
    try:
        table = json.loads(Path(args.table).read_text(encoding="utf-8"))
        store = Path(table["store"])
        files = {f["from"]: f["to"] for f in table["files"]}
        refs, sources = table["references"], table["sources"]
        sums = {f["from"]: f["sha256"] for f in table["files"]}
        for ref in refs:
            ref["file"], ref["line"], ref["col"], ref["text"], ref["form"], ref["status"], ref["target"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Stop(INCONCLUSIVE, f"이관표를 읽지 못했다: {args.table}. {type(error).__name__}: {error}")
    if not store.is_dir():
        raise Stop(INCONCLUSIVE, f"문서 저장소가 없다: {store}")

    problems = []
    used, new_numbers = used_numbers(store), {"slice": set(), "domain": set(), "adr": set()}
    seen = {}
    for key, to in files.items():
        if not safe(to):
            problems.append(f"{key}: 새 이름이 tstack의 폴더의 안이 아니다: {to}")
            continue
        if to in seen:
            problems.append(f"{key}: 새 이름이 {seen[to]}와 같다: {to}")
        seen[to] = key
        if os.path.lexists(store / to):
            problems.append(f"문서 저장소에 이미 있다: {to}")
        folder, stem = to.split("/", 1)[0], posixpath.splitext(posixpath.basename(to))[0]
        dated = DATED.match(stem) if folder == "journal" else None
        m = NUMBERED.match((dated.group(2) or "") if dated else stem)
        if m and to.count("/") == 1:
            new_numbers[folder if folder in SINGLE else "slice"].add(int(m.group(1)))
    for kind, numbers in new_numbers.items():
        for n in sorted(numbers & used[kind]):
            problems.append(f"문서 저장소가 이미 쓴 번호다: {kind} {n:02d}")
    for ref in refs:
        where = f"{ref['file']}:{ref['line']}"
        if ref["file"] not in files or ref["status"] == KEEP:
            continue
        if ref["status"] == UNRESOLVED:
            problems.append(f"{where} 풀리지 않은 참조: {ref['text']}")
        elif ref["status"] not in (RESOLVED, SUSPICIOUS):
            problems.append(f"{where} 모르는 status: {ref['status']}")
        elif ref["target"] not in files:
            problems.append(f"{where} 참조의 대상이 이관표의 files에 없다: {ref['target']}")
    if problems:
        raise Stop(FAIL, *problems)

    ready = []
    for key, to in files.items():
        name, rel = key.split("/", 1)
        try:
            data = Path(sources[name]["path"], rel).read_bytes()
        except (OSError, KeyError) as error:
            problems.append(f"{key}: 원천을 읽지 못했다: {error}")
            continue
        if hashlib.sha256(data).hexdigest() != sums[key]:
            problems.append(f"{key}: 이관표를 만든 뒤에 원천이 바뀌었다. plan을 다시 한다")
            continue
        mine = [r for r in refs if r["file"] == key and r["status"] != KEEP]
        if mine:
            text, wrong = rewrite(data.decode("utf-8"), mine, to, files)
            problems += wrong
            data = text.encode("utf-8")
        ready.append((store / to, data))
    if problems:
        raise Stop(FAIL, *problems)

    day, n = datetime.date.today().isoformat(), 1
    record = store / f"gathered-{day}.json"
    while os.path.lexists(record):
        n += 1
        record = store / f"gathered-{day}-{n}.json"
    ready.append((record, dump(table).encode("utf-8")))
    written = []
    try:
        for path, data in ready:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "xb") as file:  # 있는 파일은 덮어쓰지 않는다
                written.append(path)
                file.write(data)
    except OSError as error:
        for path in written:
            path.unlink()
        raise Stop(FAIL, f"쓰지 못했다. 이번에 쓴 파일 {len(written)}개를 지웠다: {error}")
    left = sum(r["status"] == SUSPICIOUS for r in refs)
    print(f"통과: apply (문서 {len(files)}개, 참조 {sum(r['status'] != KEEP for r in refs)}곳. 의심스러운 채로 쓴 참조 {left}곳)")
    print(f"이관표의 사본: {record}")
    return PASS


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("plan")
    d.add_argument("--to", required=True, help="문서 저장소의 뿌리")
    d.add_argument("--from", dest="sources", action="append", required=True, metavar="이름=폴더", help="원천. 안에 tstack의 폴더가 있는 폴더다. 여러 번 준다")
    d.add_argument("--alias", dest="aliases", action="append", metavar="이름=별칭", help="글에서 그 원천을 부르는 말. 여러 번 준다")
    d.add_argument("--not-source", dest="strangers", action="append", metavar="말", help="원천이 아닌 저장소나 도구를 부르는 말. 뒤의 번호를 의심스럽다고 표시한다. 여러 번 준다")
    d.add_argument("--started", action="append", metavar="원천/경로=날짜", help="문서의 시작한 날짜를 정한다. 여러 번 준다")
    d.add_argument("--out", required=True, help="이관표의 파일. 문서 저장소와 원천의 밖이다")
    d.set_defaults(fn=cmd_plan)
    a = sub.add_parser("apply")
    a.add_argument("table", help="이관표의 파일")
    a.set_defaults(fn=cmd_apply)
    args = p.parse_args()
    try:
        sys.exit(args.fn(args))
    except Stop as stop:
        print("실패: 아무것도 쓰지 않았다" if stop.code == FAIL else "미확정")
        for line in str(stop).splitlines():
            print(f"  - {line}")
        sys.exit(stop.code)


if __name__ == "__main__":
    main()
