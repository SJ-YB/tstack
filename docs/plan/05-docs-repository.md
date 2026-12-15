# Plan 05. 문서를 다른 저장소에 둔다

- 상태: 승인 (사용자가 결정, 2026-12-15, 일지 2026-12-15-05-docs-repository의 스텝 2). AI가 제안했다. 사용자가 묶어서 승인했다. 하나씩 보지는 않았다. 구현은 사용자의 지시가 있을 때 시작한다.
- 입력: [Spec 05](../spec/05-docs-repository.md), [ADR-0008](../adr/0008-docs-in-another-repository.md), [ADR-0005](../adr/0005-journal-by-slice.md), [ADR-0003](../adr/0003-version-and-release.md), [ADR-0004](../adr/0004-verification.md). Domain은 없다. 말은 Spec 05에 있다.

## 방식

- 모든 작업은 테스트 먼저다. 실패하는 테스트 → 파일을 고친다 → 통과 → 정리.
- 작업 하나가 끝나면 검사를 모두 돌리고, 일지를 쓴다. 일지는 `docs/journal/YYYY-MM-DD-05-docs-repository.md`다.
- 작업 하나는 사용자의 확인을 받은 뒤에 다음으로 간다.
- push와 태그는 사용자의 지시가 있을 때 한다.

## 작업 순서

| # | 작업 | 검증할 내용 |
|---|---|---|
| 1 | `tstack-check.py`의 `journal`, `slice`, `trace`를 고친다. `tstack`의 `version`을 `0.5.0`으로 올린다. | AC-51.1 ~ AC-51.4, AC-52.1 ~ AC-52.3, AC-53.1 ~ AC-53.3. ADR-0008의 규칙 1, 2. 앞의 테스트 205개의 결과가 바뀌지 않는다. 처음부터 통과하는 테스트는 결함을 넣어서 실패를 본다. |
| 2 | 스킬의 글을 고친다: `journal-format.md`, `wrap-up.md`, `plan-task.md`, `conformance.md`, `status.md`, `GUIDE.md`. ADR-0005의 상태의 줄에 영향을 적는다. | AC-54.1 ~ AC-54.4. `tstack-check.py self`와 `keywords`가 통과한다. ADR-0005의 상태의 줄이 Spec 05를 가리킨다. 사용자가 그 줄을 확인한다. |
| 3 | `tstack` `0.5.0`을 릴리스한다. push의 앞에 사용자에게 다시 묻는다. | AC-55.1. ADR-0003의 릴리스의 순서. `trace --tests tests --slice 05-docs-repository`가 통과한다. 전체 테스트가 통과한다. |

ADR-0004의 규칙 15의 테스트는 작업 1의 테스트를 쓸 때까지 실패한다. ADR-0008의 규칙 2개에 테스트가 없기 때문이다.

## 끝의 조건

- Spec 05의 수용 기준 15개에 모두 통과하는 테스트가 있다.
- ADR-0008의 규칙 2개에 모두 통과하는 테스트가 있다.
- 일지에 작업마다 기록이 있다.
