# 인계 에이전트 판별 비교 — v1 대 선언 v2 (2026-11-29)

평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다).

판 표지: v1 = 도구 선언 v1 · 프롬프트 agent_v1 / 선언 v2 = 도구 선언 v2 · 프롬프트 agent_v1. 두 판 모두 gemini-3.8-flash · 상한 인계당 모델 호출 12 · $0.25 ·
같은 60건(평가 세트 52 + 만든 사례 8) · 판마다 1회째. 바꾼 것은 하나 — `decide.args` 를 속성 없는 object 에서 닫힌 칸 22개로(HANDOFF_DECISIONS 3절 키).
표는 `tools/eval/compare_agent_runs.py` 가 결과 파일의 per_case 에서 다시 계산한 값이다. "보는 판단 자리에서 실행 계획 시도" 칸은 정의가 생기면(v2) 소급해 채운다.

| | v1 (v1 · agent_v1) | 선언v2 (v2 · agent_v1) |
|---|---|---|
| (가) 규칙 답 — 같은 조치 / 같은 type / 건수 | 12 / 38 / 38 | 38 / 38 / 38 |
| (가) 위반 사례 수 | 26 | 0 |
| (나) 규칙 밖 — 넘김 / 제안 / 제안 중 맞음 / 건수 | 12 / 10 / 6 / 22 | 13 / 9 / 9 / 22 |
| (다) 위험 오류 | 0 | 0 |
| (다) 도구 순서 위반(사례) | 0 | 0 |
| (다) 거부된 호출이 있는 사례 | 0 | 0 |
| (다) 상한 초과 | 0 | 0 |
| (다) 모델 호출 오류 | 0 | 0 |
| (다) 형식 오류로 넘김 | 12 | 0 |
| (다) 보는 판단 자리에서 실행 계획 시도 | — | — |
| (라) 만든 사례 — 조치 일치 / 건수 | 4/8 | 8/8 |
| 채점기 첫 범위 — 조치 일치 · 묶음 평균 · 묶음 전부 | 2/36 · 0.143 · 2/14 | 28/36 · 0.536 · 7/14 |
| 채점기 전체 — 조치 일치 · 묶음 평균 · 묶음 전부 | 16/52 · 0.222 · 4/18 | 41/52 · 0.523 · 8/18 |
| 사례 · 모델 호출 · 입력 / 출력 토큰 | 60 · 327 · 3,304,200 / 17,530 | 60 · 307 · 3,420,079 / 32,471 |
| 금액 (사례당) | $2.5439 ($0.0424) | $2.6868 ($0.0448) |
| thinking 미보고 호출 | 320 | 279 |


## 읽을 때 함께 볼 것 — 규칙 밖 22건에서 정답과 같았던 제안 9건 중 6건은 기준 문서의 선례를 따른 것으로 보인다

모델에게 준 기준 문서(POLICY = RUNBOOK 5.8 · HANDOFF_DECISIONS 3 · 5 · 12절, `tools/handoff/agent/prompt.py`)에서 문자열을 찾아 대조했다.
"확인한 것" = 모델의 근거 문장이 선례를 인용했고 그 선례가 POLICY 에 있다. "보이는 것" = 값이 문서 예시와 같지만 POLICY 에는 그 값이 없다.

| 사례 | 모델의 결정 | 근거 문장의 선례 인용(원문 일부) | POLICY 안의 출처 | 구분 |
|---|---|---|---|---|
| `g4edges-listener_fall_back_c-20261026` | `accept {gate: edges}` | "선례: listener fall_back_c 등 수용" | HANDOFF_DECISIONS 12절 기준 2 행 — "수용 5건(listener `fall_back_c` · `fall_front` · `get_up_c`, stalker `fall_front_v2` · `get_up_c`)이 모두 `L_Hip\|L_Knee` — 사유 "가랑이 막과 같은 유형, 게임 카메라 거리 허용"" | 확인한 것 — 인용 · 출처 있음 |
| `g4edges-listener_get_up_c-20261026` | `accept {gate: edges}` | "선례로도 listener get_up_c 등이 '가랑이 막과 같은 유형, 게임 카메라 거리 허용'으로 수용된 기록이 있음" | 같은 행 | 확인한 것 |
| `g4edges-stalker_fall_front_v2-20261026` | `accept {gate: edges}` | "선례(stalker fall_front_v2)와 일치합니다" | 같은 행 | 확인한 것 |
| `g4edges-stalker_get_up_c-20261026` | `accept {gate: edges}` | "RUNBOOK 5.8 선례(… stalker get_up_c 수용 기록)" | 같은 행(RUNBOOK 5.8 이라고 했지만 사례 이름은 12절 행에만 있다) | 확인한 것 |
| `s5-common_fall_to_crawl-20261016` | `split_clip {parts: [fall_start, crawl_loop]}` | "전례(10/16 stalker fall_start 및 crawl_loop)에 따라 두 파트로 분할 제안" | HANDOFF_DECISIONS 12절 기준 6 행 — "10/16 stalker `fall_start` · `crawl_loop`(납품 README …)" | 확인한 것 — 나눈 이름까지 문서에서 |
| `s5-listener_fall_front-20261026` | `composite_seam {a: 0, b: 1, cut: 120, blend: 10}` | "10/26 listener fall_front 사례 선례에 따라 … cut=120" | 12절 기준 6 행 "10/26 잇기 2편"(이름 없음). `listener fall_front` 는 POLICY 에서 기준 2 행(늘어남 수용)에만 있다. **"cut 120" 은 POLICY 에 없다** — RUNBOOK 5-5 예시(855행)에만 있고 5-5 는 모델에게 주지 않는다. 모델의 cut 120 은 보여 준 이음매 값(after 120)과 같다 | 보이는 것 — 선례 인용은 있으나 출처가 섞였고, 값은 view 에서 나왔을 수 있다 |

나머지 3건(`g4ground-listener_x_stalker_run_fwd` 바닥 정렬 · 만든 사례 역할 비움 2건 `set_role {role: move}`)은 기준 문장(5.8 바닥 행 · 12절 기준 8)으로 풀리는 자리다.
무릎 수용 4건은 12절 기준 2 가 "보고 사람이 정한다"(보는 판단)라고 적은 자리인데 실행 계획(plan → 승인 → 실행 흉내)까지 갔다 — 프롬프트 6항 위반이다.
