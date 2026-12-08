# 작업 일지 — 2026-12-08

단계: **구현** (Plan 03)

앞의 일지: [2026-12-08](2026-12-08.md). 옛 일지다. 이 슬라이스의 킥오프, 설계, 작업 1 ~ 4는 그 일지의 스텝 48 ~ 75에 있다. 이 일지의 스텝의 번호는 1부터 센다 (AC-31.2).

## 스텝 1 — Plan 03의 작업 5: 이 저장소의 `CLAUDE.md`, 새 일지로 옮긴다

**요청**: "작업 4를 커밋하고, 작업 5(이 저장소의 CLAUDE.md를 고치고, 이 작업부터 새 일지에 쓰기)를 시작." 작업 4의 커밋은 옛 일지의 스텝 75다.

**세션의 슬라이스**: `03-journal-by-slice`. 사용자가 정했다 (브레인스토밍 03의 D9, Plan 03의 작업 5). `slice`의 출력은 아래의 "실제의 표면"에 있다.

**한 일 (순서대로)**:

1. 기준: 테스트 182개, 모두 통과. `trace` 77/79 (AC-31.10, AC-33.3이 없다).
2. `tests/test_journal_text.py`에 테스트 2개를 더했다. `test_ac31_10_…`: `CLAUDE.md`가 새 경로를 적고 옛 경로를 적지 않는다. `test_ac33_3_…`: 옛 일지 4개(`2026-11-20.md`, `2026-11-21.md`, `2026-11-23.md`, `2026-12-08.md`)가 그 이름으로 추적되고, 옛 모양의 일지는 그 4개뿐이다.
3. 돌렸다. `test_ac31_10_…`이 실패했다. 이유: `CLAUDE.md`에 새 경로가 없다. `test_ac33_3_…`은 처음부터 통과했다. "절대 ~해서는 안 된다"의 규칙이다. 결함으로 빨강을 봤다 (아래의 표).
4. 고치기 전에 `slice`를 돌렸다 (아래의 표).
5. `CLAUDE.md`의 일지의 경로를 `docs/journal/YYYY-MM-DD-<슬라이스>.md`로 고쳤다.
6. 결함 5개를 임시의 worktree에서 하나씩 넣었다.
7. 이 일지를 새 일지로 만들었다. 옛 일지에는 더 쓰지 않는다.
8. 이 저장소의 스크립트로 `slice`와 `journal --slice`를 돌렸다. Plan 03의 상태의 줄에 "작업 5를 끝냈다"를 적었다.

**검증**:

| 검증할 내용 | 판정 | 증거 |
|---|---|---|
| AC-31.10 | 확인 | `test_ac31_10_…`. 고치기 전에 실패했다 |
| AC-33.3 | 확인 | `test_ac33_3_…`. 결함 H1 ~ H3으로 빨강을 봤다 |
| 전체 테스트 | 확인 | 182개 → 184개. 모두 통과한다 (건너뜀 1개) |
| `trace --tests tests` | 확인 | `테스트가 있는 ID 79/79`. 통과 |

결함을 넣은 실험 (임시의 worktree. 지웠다):

| 넣은 결함 | 잡은 테스트 |
|---|---|
| (대조군) 바꾸지 않았다 | 없음 |
| H1 옛 일지의 이름을 바꾼다 (`git mv … 2026-11-21-01-trealworld.md`) | `test_ac33_3_…` |
| H2 옛 일지를 지운다 | `test_ac33_3_…` |
| H3 새 스텝을 옛 이름의 새 날짜(`2026-12-09.md`)에 쓴다 | `test_ac33_3_…` |
| H4 `CLAUDE.md`를 옛 경로로 되돌린다 | `test_ac31_10_…` |
| H5 `CLAUDE.md`에 옛 경로를 함께 적는다 | `test_ac31_10_…` |

**결정 (AI)**:

- 새 일지의 "앞의 일지"는 옛 일지 `2026-12-08.md`를 가리킨다. 이 슬라이스의 앞의 스텝이 거기에 있다. AC-31.8의 "같은 슬라이스의 앞의 일지"를 옛 일지로까지 넓혀 읽었다. 확인이 필요하다.
- `test_ac33_3_…`은 옛 모양의 일지의 목록이 정확히 4개인지도 본다. 새 스텝을 옛 이름으로 쓰는 실수(H3)를 잡는다.

**관찰**:

- AI의 실수: 결함의 실험의 첫 실행에서 H2 ~ H4가 "잡은 테스트 없음"으로 나왔다. 임시의 worktree의 `git reset --hard`가 `tests/test_journal_text.py`도 커밋된 판(새 테스트가 없다)으로 되돌렸다. H4(`CLAUDE.md`를 옛 경로로)를 놓친 것이 이상해서 알았다. 실험마다 테스트 파일을 다시 복사하고, 새 테스트가 있는지 먼저 보게 해서 다시 돌렸다. 대조군만으로는 이 실수를 막지 못했다. 대조군은 첫 `reset`의 전에 돌았다.

**실제의 표면** (이 worktree, 이 저장소의 스크립트):

| 경우 | 끝의 코드 | 출력 |
|---|---|---|
| `slice`, 새 일지를 만들기 전 | 2 | `미확정: slice. 이 브랜치의 일지의 슬라이스가 0개다 (없음). 사용자에게 슬라이스를 묻는다` |
| `slice`, 새 일지를 만든 뒤 | 0 | `03-journal-by-slice` |
| `journal --slice 03-journal-by-slice`, 새 일지를 만든 뒤 | 0 | `통과: journal (docs/journal/2026-12-08-03-journal-by-slice.md이 바뀌었다. 스텝 1개. 바뀐 파일 4개)` |
| `journal`, 새 일지를 만든 뒤 | 2 | ``미확정: journal. --slice가 없다. 세션의 슬라이스를 준다 (`tstack-check.py slice`)`` |

설치한 `0.2.2`의 `journal`은 이제 옛 일지 `2026-12-08.md`를 찾아서 실패한다. 이 작업부터는 이 저장소의 스크립트로 일지를 검사한다 (Plan 03의 "방식"의 작업 3, 4의 단서가 끝났다).

`journal`의 출력의 "스텝 1개"는 이 일지의 스텝의 수다. 바뀐 파일의 수는 이 표를 쓰기 전의 수다.

**남은 일**:

- Plan 03의 작업 6: 스크래치의 merge의 실험.
- 결정 (AI)의 첫째(앞의 일지의 링크가 옛 일지를 가리킨다)를 사용자가 확인한다.
- 작업 4의 결정 (AI)(새 슬라이스의 식별자를 사용자가 정한다)도 확인을 기다린다 (옛 일지의 스텝 74).

## 스텝 2 — Plan 03의 작업 5를 커밋했다

**요청**: "작업 5를 커밋하고, 작업 6(스크래치 저장소에서 merge 실험)을 시작." 이 스텝은 커밋이다. 작업 6은 스텝 3이다.

**한 일 (순서대로)**:

1. `git status --short`를 읽었다. 바뀐 파일 3개, 새 파일 1개다. 모두 스텝 1이 만들거나 고쳤다.
2. 이 스텝의 일지를 썼다. 일지의 검사는 이 저장소의 스크립트로 했다: `journal --slice 03-journal-by-slice`.
3. 파일 4개를 경로로 지정해서 커밋했다. push하지 않았다.

## 스텝 3 — Plan 03의 작업 6: 스크래치의 저장소에서 merge의 실험

**요청**: "작업 5를 커밋하고, 작업 6(스크래치 저장소에서 merge 실험)을 시작." 이 스텝은 작업 6이다.

**한 일 (순서대로)**:

1. Spec 03의 E1과 브레인스토밍 03의 C1, C2를 읽었다. 실험의 순서: 기본 가지에서 두 브랜치를 만들고, 같은 날에 일지를 쓰고, 둘을 merge한다.
2. 스크래치의 폴더에 실험을 짰다. bare 저장소를 원격(`origin`)으로 두고, clone의 worktree 2개(`a`, `b`)에서 일한다. `origin/HEAD`는 clone이 만들었다 (`refs/remotes/origin/main`). 검사는 이 저장소의 `tstack-check.py`로 했다.
3. 대조군(옛 일지)과 새 일지를 같은 순서로 돌렸다. 코드의 변경은 브랜치마다 다른 파일이다 (`a.txt`, `b.txt`).
4. 한 경우를 더 봤다: `main`에 a만 merge된 뒤에 b가 fetch하고 일을 이어 간다.
5. Plan 03의 상태의 줄에 "작업 6을 끝냈다"를 적었다.

**검증**:

| 경우 | 결과 | 출력 |
|---|---|---|
| 대조군: 두 브랜치가 옛 일지 `2026-12-08.md`의 끝에 "스텝 48"을 더하고 `main`에 merge한다 | 충돌 (E1을 다시 봤다) | `CONFLICT (content): Merge conflict in docs/journal/2026-12-08.md`, 끝의 코드 1 |
| 새 일지: a는 `2026-12-09-04-alpha.md`, b는 `2026-12-09-05-beta.md`에 스텝 1을 쓴다. `main`에 a, 그 뒤에 b를 merge한다 | **충돌이 없다** | a: `Fast-forward`. b: `Merge made by the 'ort' strategy.` 충돌이 남은 파일 0개, 충돌 표시 0개 |
| merge의 뒤의 `main`의 `docs/journal` | 두 새 일지가 모두 남는다. 옛 일지는 바뀌지 않았다 | `2026-12-08.md 2026-12-09-04-alpha.md 2026-12-09-05-beta.md`. 스텝의 머리: `04-alpha`의 스텝 1, `05-beta`의 스텝 1. 번호가 슬라이스마다 1부터다 |
| 각 브랜치의 `slice`, 일지를 쓰기 전 | 미확정 (2) | `이 브랜치의 일지의 슬라이스가 0개다 (없음). 사용자에게 슬라이스를 묻는다` |
| 각 브랜치의 `slice`, 일지를 쓴 뒤 | 통과 (0) | `04-alpha`, `05-beta` |
| 각 브랜치의 `journal --slice <식별자>` | 통과 (0) | `통과: journal (docs/journal/2026-12-09-04-alpha.md이 바뀌었다. 스텝 1개. 바뀐 파일 2개)`. b도 같다 |
| a만 merge된 `origin/main`을 b가 fetch한 뒤의 `slice` | 통과 (0) | `05-beta`. 기본 가지의 a의 일지는 세지 않는다 (ADR-0005의 규칙 4) |
| 그 뒤에 b가 스텝 2를 쓰고 `journal --slice 05-beta`, `main`에 merge | 통과, 충돌이 없다 | `스텝 2개`. `Merge made by the 'ort' strategy.` |
| b가 이미 `main`에 merge된 뒤에 b에서 `slice` | 미확정 (2) | `… 0개다 (없음) …`. 리뷰 메모 1 |

판정: Plan 03의 작업 6의 끝의 조건(merge가 충돌 없이 끝난다, 두 새 일지가 모두 남는다)은 확인이다. 슬라이스 3의 목표(D2: 다른 슬라이스의 일지가 merge에서 충돌하지 않는다)를 실제의 git으로 봤다.

**결정 (AI)**:

- 실험을 한 저장소의 두 브랜치가 아니고 원격, clone, worktree 2개로 짰다. 실제의 사용(여러 worktree, `origin/HEAD`)과 같게 하려고 했다. `slice`가 `origin/HEAD`를 읽기 때문이다.
- 실험의 스크립트는 스크래치의 폴더에만 있다. 저장소에 넣지 않았다. 출력이 이 일지에 있다 (Plan 03의 조건).

**리뷰 메모**:

| # | 내용 | 종류 |
|---|---|---|
| 1 | 브랜치가 기본 가지에 merge된 뒤에 같은 브랜치에서 일을 이어 가면 `slice`는 미확정(0개)이다. merge-base가 브랜치의 끝이 되어서 브랜치만의 일지가 없어진다. ADR-0005의 규칙 4대로의 동작이다. 틀린 슬라이스를 고르지 않는다. AI가 묻는다 (AC-31.7). 이 저장소에서도 `journal-by-slice`를 `main`에 merge한 뒤에 이 브랜치를 이어 쓰면 그렇게 된다 | 확인 |

**관찰**:

- AI의 실수: 첫 실행에서 zsh가 `$G`(`git -c commit.gpgsign=false`)를 낱말로 나누지 않았다. `command not found`로 알았다. 옛 일지의 스텝 72와 같은 원인이다. 두 번째다. 스크립트를 파일로 써서 bash로 돌렸다.
- AI의 실수: 대조군의 첫 판에서 두 브랜치가 같은 `app.txt`도 고쳤다. 충돌이 `app.txt`와 일지의 두 곳에서 났다. 일지의 충돌만 보이려면 코드의 변경을 다른 파일로 해야 했다. 출력의 `CONFLICT … app.txt`로 알았다. 고쳐서 다시 돌렸다.
- 첫 실행에서 우연히 본 것: 빈 bare 저장소를 clone하면 `origin/HEAD`가 없다. 그때 `slice`는 `기본 가지를 모른다: origin/HEAD가 없다`로 미확정이었다 (ADR-0005의 규칙 5).

**남은 일**:

- Plan 03의 작업 7: `tstack--v0.3.0`의 릴리스. push의 전에 사용자에게 묻는다.
- 리뷰 메모 1을 어떻게 할지 사용자가 정한다.
- 확인을 기다리는 결정 (AI) 2개: 이 일지의 스텝 1(앞의 일지의 링크), 옛 일지의 스텝 74(새 슬라이스의 식별자).

## 스텝 4 — Plan 03의 작업 6을 커밋했다

**요청**: "작업 6을 커밋하고, 작업 7(tstack--v0.3.0 릴리스)을 시작." 이 스텝은 커밋이다. 작업 7은 스텝 5다.

**한 일 (순서대로)**:

1. `git status --short`를 읽었다. 바뀐 파일 2개다. 모두 스텝 3이 고쳤다.
2. 이 스텝의 일지를 썼다. `journal --slice 03-journal-by-slice`로 검사했다.
3. 파일 2개를 경로로 지정해서 커밋했다. push하지 않았다.

## 스텝 5 — Plan 03의 작업 7: `tstack` `0.3.0`의 릴리스의 준비

**요청**: "작업 6을 커밋하고, 작업 7(tstack--v0.3.0 릴리스)을 시작." 이 스텝은 작업 7의 앞부분이다. 태그와 push는 사용자의 답을 기다린다.

**한 일 (순서대로)**:

1. ADR-0003의 릴리스의 순서를 읽었다: `version`을 올린다 → 검사가 통과한다 → 커밋한다 → `claude plugin tag` → push(사용자의 지시).
2. 1번은 작업 2에서 했다 (`0.3.0`, 커밋 `3f46bf0`).
3. 검사를 모두 돌렸다 (아래의 표).
4. `claude plugin tag plugins/tstack --dry-run`을 돌렸다. 태그는 만들지 않았다.
5. 지난 릴리스의 태그의 자리를 봤다. `tstack--v0.2.2`는 `origin/main` 위에 있다. 옛 일지 2026-11-21의 스텝 34: push → CI의 성공 → 태그의 순서였다.
6. 이 브랜치는 `main`보다 커밋 10개 앞에 있다 (이 스텝의 커밋을 세면). 태그의 자리와 push를 사용자에게 묻는다.

**검증**:

| 검증할 내용 | 판정 | 증거 |
|---|---|---|
| 전체 테스트 (Python 3.14) | 확인 | `Ran 184 tests`, `OK (skipped=1)` |
| 전체 테스트 (Python 3.9.6, CI의 가장 낮은 판) | 확인 | `Ran 184 tests`, `OK (skipped=1)` |
| ADR-0004의 규칙 15, Spec 01의 AC-5 | 확인 | `-k test_adr0004_15 -k test_ac5_`: 7개 통과 |
| `trace --tests tests` | 확인 | `통과: trace (수용 기준 71개, 규칙 8개, 테스트가 있는 ID 79/79)`. Spec 03의 살아 있는 수용 기준은 25개다 |
| `keywords`, `self`, `journal --slice 03-journal-by-slice` | 확인 | 통과 |
| `claude plugin validate plugins/tstack` | 확인 | `✔ Validation passed` |
| `claude plugin tag plugins/tstack --dry-run` | 확인 | `would create tag tstack--v0.3.0 at HEAD`. 명령: `git tag -a tstack--v0.3.0 -m "tstack 0.3.0"`, `git push origin refs/tags/tstack--v0.3.0` |
| CI | 미확정 | push하지 않았다. `.github/workflows/check.yml`은 push와 pull_request에서 돈다 |

**질문 (AI)**: 태그를 어디에 두고 언제 push하는가.

| 선택지 | 내용 |
|---|---|
| A (권장) | 이 브랜치를 `origin/main`에 fast-forward로 push한다 → CI의 성공을 본다 → `main`의 그 커밋에 태그를 만들고 push한다. 지난 릴리스와 같은 순서다 |
| B | 이 브랜치의 HEAD에 태그를 만들고, 브랜치와 태그를 push한다. `main`에는 뒤에 merge한다 |
| C | 태그를 로컬에만 만든다. push는 뒤에 정한다 |

**남은 일**:

- 사용자의 답의 뒤에 태그와 push를 한다. 그 출력을 다음 스텝의 일지에 적는다.

## 스텝 6 — 릴리스: `origin/main`에 push했다. fork에서 CI가 돌지 않는다

**요청**: "권장대로." 스텝 5의 질문의 답이다.

**답 (사용자)**: A. 이 브랜치를 `origin/main`에 fast-forward로 push한다 → CI의 성공을 본다 → 그 커밋에 태그를 만들고 push한다.

**한 일 (순서대로)**:

1. 스텝 5의 일지를 커밋했다 (`60c5adb`).
2. `git fetch origin`의 뒤에 `origin/main`이 HEAD의 조상인 것을 봤다. `git push origin HEAD:main`: `7a7f999..60c5adb  HEAD -> main`. `upstream`에는 push하지 않았다.
3. CI를 기다렸다. 약 200초 동안 실행이 생기지 않았다.
4. 원인을 봤다 (아래의 표). 태그는 만들지 않았다.

**검증**:

| 검증할 내용 | 판정 | 증거 |
|---|---|---|
| `origin/main`이 `60c5adb`다 | 확인 | `gh api repos/helloybz/tstack/branches/main`: `60c5adb` |
| fork의 CI의 실행 | 없음 | `actions/runs`의 `total_count`: 0. `60c5adb`의 `check-runs`: 0 |
| fork의 Actions의 설정 | 켜져 있다 | `actions/permissions`: `enabled: true`. workflow `check`는 `active` |
| upstream의 CI | 돈다 | `tobyilee/tstack`의 마지막 3개의 실행이 `success`다. 지난 릴리스의 CI는 upstream의 CI였다 |
| 원인 | 추정 | GitHub는 fork의 workflow를 저장소의 주인이 Actions의 탭에서 한 번 허락하기 전에는 돌리지 않는다. API의 설정으로는 이 상태가 보이지 않는다 |

**질문 (AI)**: CI가 없는 상태에서 태그를 어떻게 하는가.

| 선택지 | 내용 |
|---|---|
| A1 (권장) | 사용자가 fork의 Actions의 탭에서 workflow를 허락한다. 그 뒤에 AI가 이 일지의 커밋을 `origin/main`에 push한다. 그 push가 CI를 돌린다. CI가 성공하면 그 커밋에 태그를 만들고 push한다 |
| A2 | CI 없이 `60c5adb`에 태그를 만들고 push한다. 증거는 로컬의 테스트(Python 3.14, 3.9.6, macOS)뿐이다. CI의 다른 OS는 보지 못한다 |

**관찰**:

- 지난 릴리스의 "CI의 성공"은 upstream의 저장소에서 본 것이었다. fork로 옮긴 뒤의 첫 릴리스에서 fork의 CI가 한 번도 돌지 않았다는 것을 알았다. Plan 03은 이것을 가정하지 않았다.

## 스텝 7 — 릴리스: CI가 성공했고 `tstack--v0.3.0`을 push했다

**요청**: "A1". 스텝 6의 질문의 답이다.

**답 (사용자)**: A1. 사용자가 fork의 Actions를 허락한다. AI가 커밋을 push해서 CI를 돌리고, 성공하면 태그를 만든다.

**한 일 (순서대로)**:

1. 스텝 6의 일지를 커밋했다 (`f4382d8`).
2. `git push origin HEAD:main`: `60c5adb..f4382d8  HEAD -> main`. fast-forward다.
3. fork의 첫 CI가 돌았다 (실행 `48039208951`). 끝까지 기다렸다.
4. HEAD가 `origin/main`과 같고 작업 트리가 깨끗한 것을 봤다. `claude plugin tag plugins/tstack --push`를 돌렸다 (ADR-0003의 규칙 6).
5. 원격의 태그를 봤다. 새 태그를 기준으로 전체 테스트를 다시 돌렸다.
6. Plan 03의 상태의 줄에 "작업 7을 끝냈다"를 적었다.

**검증**:

| 검증할 내용 | 판정 | 증거 |
|---|---|---|
| fork의 CI | 확인 | 실행 `48039208951`: `success`. job: `check (Python 3.x)` success, `check (Python 3.9)` success, `install from GitHub` success |
| 태그의 생성과 push | 확인 | `✔ Created tag tstack--v0.3.0`, `✔ Pushed to origin` |
| 원격의 태그 | 확인 | `git ls-remote --tags origin`: `refs/tags/tstack--v0.3.0^{}`가 `f4382d8…`이다 |
| 태그가 `origin/main` 위에 있다 | 확인 | `git merge-base --is-ancestor tstack--v0.3.0 origin/main` |
| 새 태그의 뒤의 전체 테스트 | 확인 | `Ran 184 tests`, `OK (skipped=1)`. 버전의 검사(Spec 01의 AC-5)가 새 태그를 기준으로 통과한다 |
| Plan 03의 작업 7의 끝의 조건 | 확인 | `trace` 79/79 (스텝 5), 전체 테스트, ADR-0004의 규칙 15 (스텝 5, 이 스텝) |

**지키지 못한 것**:

- ADR-0003의 릴리스의 순서는 "태그 → push"다. 이번에는 "push → CI → 태그 → 태그의 push"로 했다. 지난 릴리스(옛 일지 2026-11-21의 스텝 34)와 같은 순서다. 사용자가 A(스텝 5)로 골랐다. ADR-0003의 글과 실제의 순서가 다르다. ADR-0003을 고칠지 사용자가 정한다.

**관찰**:

- 사용자가 Actions를 허락한 뒤의 첫 push에서 CI가 바로 돌았다. 스텝 6의 원인의 추정(fork의 workflow는 주인의 허락이 필요하다)과 맞는다. 확인은 아니다. 허락의 화면은 보지 못했다.

**남은 일**:

- 이 일지의 커밋(스텝 7)은 태그의 뒤의 커밋이다. push는 사용자가 정한다.
- 리뷰 메모: 옛 일지의 스텝 70의 2(뿌리의 가정), 이 일지의 스텝 3의 1(merge된 브랜치를 이어 쓰면 `slice`가 미확정).
- 확인을 기다리는 결정 (AI): 이 일지의 스텝 1(앞의 일지의 링크), 옛 일지의 스텝 74(새 슬라이스의 식별자를 사용자가 정한다).
- Spec 03, ADR-0005, ADR-0006의 문서 전체의 승인.
- ADR-0003의 릴리스의 순서의 글 (위의 "지키지 못한 것").
