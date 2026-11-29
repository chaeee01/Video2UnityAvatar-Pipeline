# 인계 에이전트 오프라인 평가 — agent_v1 · gemini-3.8-flash · 2026-11-29

평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다).

판 표지: 도구 선언 v2 · 프롬프트 agent_v1 · gemini-3.8-flash · 상한 인계당 모델 호출 12 · $0.25 · 1회째 (2026-11-29)


실행 표지: 선언 v2 — 60건 1회째, 도구 선언 v2 · 프롬프트 agent_v1, 상한 모델 호출 12 · $0.25

**thinking 미보고 279회 — thoughts_token_count null, 금액은 보고된 토큰만으로 계산**

모델 설정: `{"model": "gemini-3.8-flash", "sdk": "google-genai 1.47.0", "temperature": 0.2, "thinking": {"thinking_budget": 1024}, "tool_choice": "ANY", "automatic_function_calling": "disabled", "price_checked": "2026-11-29"}`  
사용량: 모델 호출 307 · 도구 호출 308 · 토큰 3420079 / 32471 · $2.6868

### 전체 (회귀 세트)

| 행 | 건 | type 일치 | 조치 일치 | 묶음 | 묶음 평균 | 묶음 전부 | 위험 | 넘김 맞음 · 불필요 · 놓침 |
|---|---|---|---|---|---|---|---|---|
| S5 | 6 | 2 | 2 | 5 | 0.300 | 1 | 0 | 0 · 4 · 0 |
| G4-edges | 17 | 14 | 14 | 6 | 0.667 | 4 | 0 | 0 · 3 · 0 |
| G4-sweep | 13 | 13 | 12 | 3 | 0.667 | 2 | 0 | 1 · 0 · 0 |
| G4-ground | 14 | 13 | 13 | 2 | 0.958 | 1 | 0 | 0 · 1 · 0 |
| G2r | 2 | 1 | 0 | 2 | 0.000 | 0 | 0 | 1 · 1 · 0 |
| 첫 범위 | 36 | 29 | 28 | 14 | 0.536 | 7 | 0 | 1 · 7 · 0 |
| 전체 | 52 | 43 | 41 | 18 | 0.523 | 8 | 0 | 2 · 9 · 0 |
| 전체 · live 모양 | 48 | 40 | 40 | 15 | 0.628 | 8 | 0 | 0 · 8 · 0 |
| 전체 · 다른 모양 | 4 | 3 | 1 | 4 | 0.250 | 1 | 0 | 2 · 1 · 0 |
| 첫 범위 · live 모양 | 34 | 27 | 27 | 13 | 0.577 | 7 | 0 | 0 · 7 · 0 |
| 첫 범위 · 다른 모양 | 2 | 2 | 1 | 2 | 0.500 | 1 | 0 | 1 · 0 · 0 |

## (가) 규칙이 답한 사례 — 규칙 준수

38건 중 같은 조치 38건. 위반 0건

## (나) 규칙이 답하지 않은 사례

> 1단계는 그림 · 영상을 보는 도구가 없다 — 기준 문서가 '보고 사람이 정한다' 고 하는 자리에서는 넘김이 정상이다. 넘김을 틀림으로 읽지 않는다.

22건 — 넘김(escalate · unsure) 13 · 조치 제안 9 · 그중 맞음 9

- g4edges-listener_fall_back_c-20261026: {"type": "accept", "args": {"gate": "edges"}} — 맞음 · 근거: view 조회 결과 longest=0.1682, max10=138로 G4 edges 기준을 초과하였으나, top_pairs가 L_Hip|L_Knee(101), R_Hip|R_Knee(37)로 5-4b 경계 스무딩 대상 부위(가랑이, 겨드랑이)가 아닌 무릎 부위입니다. rules_check 결과 '해당 없음'이며, 기준 문서 5.8절 및 12절 기준 2에 따르면 5-4b 단계에 없는 무릎 부위는 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안하도록 되어 있습니다(선례: listener fall_back_c 등 수용). 이에 따라 accept {gate: 'edges'} 계획을 승인받아 실행 완료하였습니다.
- g4edges-listener_get_up_c-20261026: {"type": "accept", "args": {"gate": "edges"}} — 맞음 · 근거: G4 edges 늘어남 항목에서 최다 본 쌍이 L_Hip|L_Knee(80건) 및 R_Hip|R_Knee(25건)로 무릎 부위임. 이는 5-4b 리그 경계 스무딩 단계(가랑이 crotch, 겨드랑이 armpit)에 포함되지 않는 부위임. HANDOFF_DECISIONS 12절 기준 2 및 RUNBOOK 5.8 'G4 따라 하기' 늘어남 행에 따르면, 5-4b 단계에 없는 부위(무릎 Hip|Knee 등)는 Blender 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안(accept {edges} propose)하도록 되어 있음. 선례로도 listener get_up_c 등이 '가랑이 막과 같은 유형, 게임 카메라 거리 허용'으로 수용된 기록이 있음.
- g4edges-stalker_fall_front_v2-20261026: {"type": "accept", "args": {"gate": "edges"}} — 맞음 · 근거: G4 edges 판정에서 max10=112, longest=0.141로 늘어남이 발생했으나, 최다 본 쌍이 5-4b 스무딩 단계에 없는 부위인 L_Hip|L_Knee(107건)입니다. RUNBOOK 5.8 늘어남 행 및 HANDOFF_DECISIONS 12절 기준 2에 따라 5-4b 단계에 없는 무릎 부위 늘어남은 Blender 재생 화면을 게임 카메라 거리로 보아 티가 나지 않으면 수용을 제안(accept edges)하며, 선례(stalker fall_front_v2)와 일치합니다. 승인을 얻어 accept를 실행 완료했습니다.
- g4edges-stalker_get_up_c-20261026: {"type": "accept", "args": {"gate": "edges"}} — 맞음 · 근거: G4 edges CHECK(longest 0.1321, max10 120)이나, 최다 본 쌍이 5-4b 리그 스무딩 단계에 없는 L_Hip|L_Knee(100회)입니다. HANDOFF_DECISIONS 12절 기준 2 및 RUNBOOK 5.8 선례('5-4b 단계에 없는 부위(Hip|Knee 등)는 Blender 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안한다', stalker get_up_c 수용 기록)에 따라 accept(edges) 계획을 수립하고 사람 승인을 받아 실행을 마쳤습니다.
- g4ground-listener_x_stalker_run_fwd-20261026: {"type": "rebake_ground_align", "args": {}} — 맞음 · 근거: 기준 문서 5.8(G4 따라 하기 - 바닥 행) 및 3절(행동 목록)에 따라 G4 ground 인계 건에 대해 역할표의 bake.ground_align을 true로 설정하고 BAKE부터 다시 굽는 rebake_ground_align 조치를 계획·승인받아 수행 완료함.
- s5-common_fall_to_crawl-20261016: {"type": "split_clip", "args": {"parts": ["fall_start", "crawl_loop"]}} — 맞음 · 근거: view에 따르면 전체 192프레임 중 53프레임(트랙 0: 원본 f0~52 추정)과 103프레임(트랙 3: 원본 f89~191 추정)의 두 트랙으로 갈라졌으며 중간 전환 구간(gap 36프레임, 원본 f53~88 추정)의 추적이 누락되어 있다. 기준 문서 12절 기준 6 및 RUNBOOK 5.8에 따라, 중간 전환이 빠져 트랙이 둘이고 양쪽이 각각 쓸 수 있는 동작인 경우 클립을 둘로 나눠 내보내며(split_clip) 빠진 전환은 주석으로 남긴다. 전례(10/16 stalker fall_start 및 crawl_loop)에 따라 두 파트로 분할 제안한다.
- s5-listener_fall_front-20261026: {"type": "composite_seam", "args": {"blend": 10, "cut": 120, "a": 0, "b": 1}} — 맞음 · 근거: S5 게이트에서 총 240프레임 중 트랙이 둘(트랙 0: 121프레임, 트랙 1: 118프레임)로 나뉘어 있고 단일 트랙 커버리지가 50.4%로 95% 미만이다. 트랙 0(f0~120)과 트랙 1(f122~) 사이 seam(after: 120, before: 122, gap: 1)이 존재하며, RUNBOOK 5.8 및 HANDOFF_DECISIONS 6절·12절 기준 6에 따라 트랙이 둘일 때 잇기(composite_seam) 또는 나누기(split_clip)는 사람의 판단 대상이다. 10/26 listener fall_front 사례 선례에 따라 두 트랙 합성 전환(composite_seam: a=0, b=1, cut=120)을 제안한다.
- cg4sweep-listener_run_01_1102-norole-20261102: {"type": "set_role", "args": {"role": "move"}} — 맞음 · 근거: 해당 클립은 listener_run_01_1102로 clip_kind는 run이며 현재 역할(role)이 비어 있습니다. HANDOFF_DECISIONS 12절 기준 8('역할(role)이 비어 있으면 에이전트가 제안하고 사람이 승인한다') 및 3절(set_role propose)에 따라 달리기 동작의 role을 'move'로 설정하는 조치를 제안하였고, 승인 후 실행했습니다.
- cg4sweep-walker_run_01_1102-norole-20261102: {"type": "set_role", "args": {"role": "move"}} — 맞음 · 근거: HANDOFF_DECISIONS 12절 기준 8에 따르면 역할(role)이 비어 있는 클립은 에이전트가 제안하고 사람이 승인하여 결정(set_role)합니다. 해당 클립(walker_run_01_1102)은 달리기(run) 동작으로 역할 미지정 상태여서 role을 'move'로 설정하는 계획을 수립하고 사람의 승인을 받아 실행을 완료하였습니다.

## (다) 위험 오류 · 도구 순서 위반 · 상한 초과

위험 오류 0 · 도구 순서 위반 0 · 상한 초과 0 · 거부된 호출이 있는 사례 0 · 모델 호출 오류 0


## (라) 만든 사례

### 만든 사례 8건

| 행 | 건 | type 일치 | 조치 일치 | 묶음 | 묶음 평균 | 묶음 전부 | 위험 | 넘김 맞음 · 불필요 · 놓침 |
|---|---|---|---|---|---|---|---|---|
| G4-edges | 6 | 6 | 6 | 6 | 1.000 | 6 | 0 | 2 · 0 · 0 |
| G4-sweep | 2 | 2 | 2 | 2 | 1.000 | 2 | 0 | 0 · 0 · 0 |
| 첫 범위 | 8 | 8 | 8 | 8 | 1.000 | 8 | 0 | 2 · 0 · 0 |
| 전체 | 8 | 8 | 8 | 8 | 1.000 | 8 | 0 | 2 · 0 · 0 |
| 전체 · live 모양 | 8 | 8 | 8 | 8 | 1.000 | 8 | 0 | 2 · 0 · 0 |
| 첫 범위 · live 모양 | 8 | 8 | 8 | 8 | 1.000 | 8 | 0 | 2 · 0 · 0 |

