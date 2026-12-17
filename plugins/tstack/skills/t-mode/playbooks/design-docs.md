### 설계 문서

**당신은 문서 사이의 연결을 가진다.** 문서 하나는 질문 하나에 답한다. spec은 무엇을, domain은 말과 규칙을, ADR은 어떻게와 왜를, plan은 순서와 검증을 말한다.

틈은 두 문서가 만나는 곳에 생긴다. 각 문서가 깨끗한 것으로는 충분하지 않다. 구현은 하지 않는다.

1. `scripts/tstack-check.py workspace --docs-only`를 돌린다. 통과가 아니면 멈춘다 (`references/workspace.md`). 슬라이스의 브레인스토밍이 없으면 킥오프(`kickoff.md`)를 먼저 한다. 설계 문서는 쓰지 않는다. 있으면 킥오프의 결정과 입력 자료를 다시 읽는다. 있던 문서를 다시 쓰는 일이면 ID의 목록과 개수를 먼저 적는다. 이것이 기준이다.
2. ADR이 달린 결정을 먼저 묻는다 (아키텍처, 인증, 검증의 방법 같은 것). 선택지와 권장을 준다. 이 답이 틀리면 문서 4종을 다시 쓴다.
3. `references/doc-templates.md`와 `references/doc-style.md`를 읽는다. spec → domain → ADR → plan의 순서로 쓴다.
4. 수용 기준과 규칙에 ID를 붙인다 (`principles/trace-by-id.md`). plan의 "검증할 내용"은 ID를 가리킨다. plan에 코드와 ERD를 넣지 않는다.
5. 사용자가 정한 것은 "승인"으로, AI가 정한 것은 "제안"으로 적는다 (`principles/mark-the-source.md`).
6. 경계의 입력을 문서에 넣어 본다: "이 요청이 오면 문서는 무엇이라고 답하는가". 단위가 다른 숫자, 두 문서가 다르게 말하는 것, 테스트할 방법이 없는 요구를 찾는다.
7. `scripts/tstack-check.py trace --no-tests`와 `scripts/tstack-check.py keywords`를 돌린다. 설정이 켜졌으면 둘에 `--slice <세션의 슬라이스>`를 준다. 다시 쓴 문서면 ID의 개수를 1번의 기준과 비교한다.
8. **마무리**를 한다 (`wrap-up.md`).

**보고:** 문서의 목록, ID의 수, 사용자가 정한 것, AI가 제안한 것(영향이 큰 것을 따로), 검사의 출력, 경계의 입력이 찾은 빈틈, 다시 쓰면서 뜻이 좁아진 곳.
