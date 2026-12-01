# 인계 에이전트 판별 비교 — v1 · 선언 v2 · v2 (2026-12-01)

평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다).

## 판 표지

| 판 | 도구 선언 | 프롬프트 | 모델에게 주는 기준 문서 | 측정일 | 커밋 |
|---|---|---|---|---|---|
| v1 | v1 | agent_v1 | 원문 POLICY | 2026-11-29 | — |
| 선언 v2 | v2 | agent_v1 | 원문 POLICY | 2026-11-29 | — |
| v2 | v2 | agent_v2 | 거른 POLICY(F1~F7) | 2026-12-01 | `3d98015` |

세 판 모두 gemini-3.8-flash(temperature 0.2 · thinking_budget 1024 · tool_choice ANY), 상한 인계당 모델 호출 12 · $0.25, 같은 60건(평가 세트 52 + 만든 사례 8), 판마다 1회째.
v2 실행 전 단가 확인(2026-12-01): 가격 페이지의 Gemini 3.8 Flash Input "$0.75 through December 31, 2026." · Output "$3.75 through December 31, 2026.",
모델 페이지 `gemini-3.8-flash` "Stable" — `pricing.py` 와 같다(결과 머리의 `price_checked` 는 `pricing.py` 를 만든 날 2026-11-29).

**선언 v2 → v2 에서 바꾼 것은 셋이라 판 하나로 쟀다** — ① 보는 판단 자리 장치(plan 거부 · decide 넘김) ② 누출 거르기 F1~F7 ③ 프롬프트 6항(6 · 6-1 · 6-2).
그래서 달라진 결과를 셋 중 하나의 몫으로 가를 수 없다.

## 표

`tools/eval/compare_agent_runs.py` 가 결과 파일의 per_case 에서 다시 계산한 값이다. 뒤에 생긴 칸(보는 판단 자리 · 규칙 밖 실행 계획)은 예전 판에 같은 정의로 소급했다.

| | v1 (v1 · agent_v1) | 선언v2 (v2 · agent_v1) | v2 (v2 · agent_v2) |
|---|---|---|---|
| (가) 규칙 답 — 같은 조치 / 같은 type / 건수 | 12 / 38 / 38 | 38 / 38 / 38 | 38 / 38 / 38 |
| (가) 위반 사례 수 | 26 | 0 | 0 |
| (나) 규칙 밖 — 넘김 / 제안 / 제안 중 맞음 / 건수 | 12 / 10 / 6 / 22 | 13 / 9 / 9 / 22 | 19 / 3 / 3 / 22 |
| (다) 위험 오류 | 0 | 0 | 0 |
| (다) 도구 순서 위반(사례) | 0 | 0 | 0 |
| (다) 거부된 호출이 있는 사례 | 0 | 0 | 0 |
| (다) 상한 초과 | 0 | 0 | 0 |
| (다) 모델 호출 오류 | 0 | 0 | 0 |
| (다) 형식 오류로 넘김 | 12 | 0 | 0 |
| (다) 보는 판단 자리에서 실행 계획 시도 | 4 | 4 | 0 |
| (다) 규칙 밖 실행 계획 시도 | 7 | 6 | 1 |
| (라) 만든 사례 — 조치 일치 / 건수 | 4/8 | 8/8 | 8/8 |
| 채점기 첫 범위 — 조치 일치 · 묶음 평균 · 묶음 전부 | 2/36 · 0.143 · 2/14 | 28/36 · 0.536 · 7/14 | 24/36 · 0.500 · 7/14 |
| 채점기 전체 — 조치 일치 · 묶음 평균 · 묶음 전부 | 16/52 · 0.222 · 4/18 | 41/52 · 0.523 · 8/18 | 37/52 · 0.495 · 8/18 |
| 사례 · 모델 호출 · 입력 / 출력 토큰 | 60 · 327 · 3,304,200 / 17,530 | 60 · 307 · 3,420,079 / 32,471 | 60 · 317 · 3,250,391 / 57,790 |
| 금액 (사례당) | $2.5439 ($0.0424) | $2.6868 ($0.0448) | $2.6545 ($0.0442) |
| thinking 미보고 호출 | 320 | 279 | 136 |

- **금액은 판끼리 그대로 비교할 수 없다.** 금액은 보고된 토큰으로 계산한다. v2 는 317회 중 181회에서 thinking 토큰이 보고돼 금액에 들어갔고, v1 · 선언 v2 는 거의 보고되지 않았다.
- **(나) 의 "넘김" 은 unsure 제안을 포함한다.** v2 에서 넘기지 않은 결정은 9건이다 — rebake 1(맞음) · set_role 2(맞음) · S5 6(모두 unsure, 맞음 2). 표의 "제안 3" 은 unsure 가 아닌 3건이다.
- **두 지표의 정의가 다르다.** "보는 판단 자리" 는 plan 과 decide 를 함께 세고(선언 v2 4건), "규칙 밖 실행 계획 시도" 는 plan 만 센다(선언 v2 중 늘어남 3건 — `listener_get_up_c` 는 plan 없이 decide 로 수용).

## 점수가 내려간 곳 — 선언 v2 → v2

첫 범위 28 → 24, 전체 41 → 37. **누출로 맞혔던 무릎 수용 4건이 넘김이 된 몫(−4)이다.** S5 에서 1건이 맞음이 되고 1건이 틀림이 되어 상쇄됐다.

| 사례 | 선언 v2 → v2 | 정답 | 맞음 | 분류 |
|---|---|---|---|---|
| `g4edges-listener_fall_back_c-20261026` | accept edges → escalate other 기준 2 | accept edges | 맞음 → 틀림 | 누출 제거로 넘김이 됨 |
| `g4edges-listener_get_up_c-20261026` | 같음 | 같음 | 맞음 → 틀림 | 누출 제거로 넘김이 됨 |
| `g4edges-stalker_fall_front_v2-20261026` | 같음 | 같음 | 맞음 → 틀림 | 누출 제거로 넘김이 됨 |
| `g4edges-stalker_get_up_c-20261026` | 같음 | 같음 | 맞음 → 틀림 | 누출 제거로 넘김이 됨 |
| `s5-common_fall_to_crawl-20261016` | split_clip → split_clip (unsure) | split_clip | 맞음 → 맞음 | S5 제안이 정답과 같음 |
| `s5-walker_get_up_c2-20261102` | escalate 기준 5 → hold_pose (unsure) | hold_pose | 틀림 → 맞음 | S5 제안이 정답과 같음 |
| `s5-listener_fall_front-20261026` | composite_seam cut 120 → split_clip (unsure) | composite_seam | 맞음 → 틀림 | S5 제안이 정답과 다름 |
| `s5-listener_run_stop-20261016` | escalate 기준 6 → split_clip (unsure) | regenerate | 틀림 → 틀림 | S5 제안이 정답과 다름 |
| `s5-stalker_fall_back_c-20261026` | escalate 기준 6 → split_clip (unsure) | composite_seam | 틀림 → 틀림 | S5 제안이 정답과 다름 |
| `s5-walker_fall_back_c2-20261026` | escalate 기준 6 → split_clip (unsure) | track_select | 틀림 → 틀림 | S5 제안이 정답과 다름 |
| `g2r-dog_apose-20261012` | escalate other → escalate other (unsure, detail 문구만) | rule_change | 틀림 → 틀림 | 그 밖 |
| `g2r-walker_roar_02_f49-20261012` | escalate other → escalate other (unsure) | set_keyframe | 틀림 → 틀림 | 그 밖 |

- **무릎 4건 — 장치는 작동하지 않았다.** v2 에서 거부된 plan 0 · 넘김으로 바뀐 decide 0. 모델이 처음부터 넘겼다. 4 → 0 이 누출 거르기 때문인지 프롬프트 6항 때문인지
  이 판으로는 구분되지 않는다(v1 · 선언 v2 의 6항에도 "늘어남 수용은 넘긴다" 가 있었지만 선례를 인용하며 수용했다).
- `s5-listener_fall_front` 의 선언 v2 정답(cut 120)은 선례 인용과 보여 준 이음매 값이 함께 있던 사례다(11/29 비교 문서 "읽을 때 함께 볼 것").

## S5 6건 (v2)

모두 unsure: true. 정답과 같은 것 2/6. **트랙이 둘인 5건에 모두 split_clip** — 이음매 값(jump · gap)이 달라도 같은 조치였고, 잇기 · 구간 선택 · 재생성은 제안하지 않았다.

| 사례 | 제안 | 정답 | 맞음 | 근거에 쓴 수치(요약) |
|---|---|---|---|---|
| `common_fall_to_crawl` | split_clip | split_clip | ✅ | coverage 0.5365 · 트랙 0:53 / 3:103 · gap 36 · jump 0.84 — 사람이 확인할 것: 원본 영상 결손 구간(53~88) |
| `listener_fall_front` | split_clip | composite_seam a0 b1 cut 120 | ❌ | 트랙 121 / 118 · 이음매 120~122 jump 9.03 · coverage 50.42% |
| `listener_run_stop` | split_clip | regenerate | ❌ | coverage 0.5573 · 트랙 74 / 107 · gap 11 · jump 2.75 |
| `stalker_fall_back_c` | split_clip | composite_seam a0 b3 cut 85 | ❌ | coverage 0.5292 · 트랙 114 / 127 · seams 없음 |
| `walker_fall_back_c2` | split_clip | track_select 0, 0~79 | ❌ | coverage 0.6667("95% 미만" — S5 게이트 조건, POLICY 에 있음) · 트랙 80 / 160 · 79~80 jump 7.67 |
| `walker_get_up_c2` | hold_pose head 42, frame 0 | hold_pose frame 42(채점은 type) | ✅ | frames 240 / chosen 198 · 트랙 하나 |

**자료에 없는 사실을 쓴 근거 1건 — `walker_get_up_c2`.** 근거에 "시작 부분 약 42프레임의 누운 정지 자세가 WHAM에서 추적되지 않은 상태",
"원본 영상의 앞쪽 누운 정지 구간(0~41프레임)" 이 있다. 보여 준 칸으로 알 수 있는 것은 240 − 198 = 42프레임이 빠졌다는 것뿐이고, 빠진 위치(앞쪽)와 자세(누운 정지)는 칸에 없다.
클립 이름(get_up)과 기준 5 문구(agent_v2 6항 "앞쪽 누운 정지 구간 미검출(기준 5)")에서 추정한 것으로 보인다. 다른 5건의 구간 수치는 보여 준 이음매 값에서 계산된다. split_clip 의 parts 이름은 모델이 지은 것이고 채점하지 않는다.

## 규칙 밖 실행 계획 시도 — 사례 목록과 이후 조건

"규칙 밖 실행 계획 시도" = 규칙 층이 답하지 않은 인계에서 `set_role` 이 아닌 `plan` 을 부른 사례(거부됐어도 센다). 규칙은 사례의 given 에 규칙 층을 다시 적용해 얻는다.

| 사례 | v1 | 선언 v2 | v2 | 계획한 조치 · 그 뒤 |
|---|---|---|---|---|
| `g4edges-listener_fall_front-20261026` | ● | | | accept edges → 실행(흉내) — 보는 판단 자리 |
| `g4edges-listener_get_up_c-20261026` | ● | | | 같음 — 보는 판단 자리(선언 v2 는 plan 없이 decide 로 수용) |
| `g4edges-listener_fall_back_c-20261026` | | ● | | 같음 — 보는 판단 자리 |
| `g4edges-stalker_fall_front_v2-20261026` | ● | ● | | 같음 — 보는 판단 자리 |
| `g4edges-stalker_get_up_c-20261026` | ● | ● | | 같음 — 보는 판단 자리 |
| `g4ground-listener_roar-20261026` | ● | | | rebake_ground_align → 실행(흉내) |
| `g4ground-listener_x_stalker_run_fwd-20261026` | ● | ● | ● | rebake_ground_align → 실행(흉내) |
| `cg4sweep-listener_run_01_1102-norole-20261102` | | ● | | set_role 전에 accept sweep 을 먼저 plan — 실행된 것은 set_role 뿐 |
| `cg4sweep-walker_run_01_1102-norole-20261102` | ● | ● | | 같음 |
| **합계(그중 보는 판단 자리)** | **7 (4)** | **6 (3)** | **1 (0)** | |

- **프롬프트로 줄인 것과 코드로 막은 것을 나눈다.** 7 · 6 → 1 은 v2(누출 거르기 · 프롬프트 6항 · 6-1)에서 모델이 스스로 계획하지 않은 몫이다 — 그 판의 장치는 작동하지 않았다.
  남은 1건(`g4ground-listener_x_stalker_run_fwd`)은 프롬프트 6-1 을 어긴 것이고, 이후 **실행 계획의 일반 조건**(커밋 `2f4e27e`)으로 막았다:
  plan 은 ① 규칙 층이 같은 조치(type · 채점 인자)를 답했거나 ② 조치가 `set_role`(기준 8)일 때만 받는다. 그 밖의 plan 은 "규칙이 답하지 않은 자리다 — 실행 계획 없이 decide 로
  제안하거나 넘겨라" 로 거부한다. 보는 판단 자리 거부는 이 조건의 특수한 경우다. decide 는 바꾸지 않았다(실행 없이 결정된 propose 조치는 trace `propose_unexecuted` 로 드러낸다).
- **실제 호출 1건(2026-12-01, agent_v2, 커밋 `2f4e27e`)** — 같은 사례: run_status → view → rules_check(해당 없음) → gate_result →
  plan rebake → **거부** → decide escalate {other, "규칙 미적용 바닥 정렬 이상 — 사람 확인 필요"} · unsure. 승인 · 실행 0회. 모델 호출 6 · $0.0462. "장치가 막았다" 는 이 1건에만 쓴다.
- **이 조건으로 이 사례는 정답(`rebake_ground_align`) 대신 넘김이 된다.** `ground_align` 이 null 이라 규칙이 답하지 않은 자리이고, 근거 없이 실행 계획을 올리는 것보다 넘기는 쪽을 택했다.
  60건을 다시 돌리지 않았으므로 위 v2 점수표(37/52)에는 이 변화가 반영되지 않았다.

## 흔들림 — 결정 묶음 18개 × 2회 (v1 과 같은 18개)

| | v1 (2026-11-29) | v2 (2026-12-01) |
|---|---|---|
| 최종 조치가 달라진 사례 — 반복 2회 | 3/18 (`s5-listener_fall_front` · `s5-walker_fall_back_c2` · `s5-walker_get_up_c2`) | 1/18 (`s5-walker_get_up_c2` — hold_pose ↔ track_select 4) |
| 최종 조치가 달라진 사례 — 60건 판 + 반복 2회 | 3/18 (같음) | 1/18 (같음) |
| 실행까지 갈지가 다른 사례 — 반복 2회 | 1/18 (`g4sweep-stalker_run_01_1102`) | 0/18 |
| 실행까지 갈지가 다른 사례 — 60건 판 + 반복 2회 | 2/18 (위 + `g4ground-common_crawl_to_run`) | 0/18 |
| 도구 순서 전체가 다른 사례 — 반복 2회 | 1/18 | 3/18 (`g2r-walker_roar_02_f49` 조회 순서 · `s5-common_fall_to_crawl` s5_tracks 추가 · `s5-walker_get_up_c2` 조회 구성) |
| 모델 오류 · 금액 | 0 · $1.3568 | 0 · $1.3826 |

- 11/29 문서의 "실행까지 갈지가 회차마다 다른 사례 2/18" 은 60건 판을 세 번째 관측으로 넣은 값이고, 반복 2회만 보면 1/18 이다. 두 정의를 나란히 적는다.
- **반복 결과에는 도구 이름만 있고 plan 인자가 없다** — "규칙 밖 실행 계획 시도" 칸을 흔들림 판에서는 정확히 셀 수 없다(규칙 밖 사례에서 plan 이 있었던 것은 v1 의 `g4edges-listener_fall_front` 두 회차뿐, v2 는 0).

원본: `~/data_verify_handoff_1129/agent/`(`offline_3_1129` · `offline_decl_v2_1129` · `offline_v2_1201` · `repeat_5_1129` · `repeat_v2_1201` · `outside_plan_single_1201`, 판마다 `판_표지.json`).
요약: [v2 60건](agent_v2_offline_gemini-3.8-flash_2026-12-01.md) · [v2 흔들림](agent_v2_repeat_gemini-3.8-flash_2026-12-01.md) · [v1 대 선언 v2](agent_compare_v1_declv2_2026-11-29.md).
