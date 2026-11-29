# 인계 에이전트 오프라인 평가 — agent_v1 · gemini-3.8-flash · 2026-11-29

평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다).

실행 표지: ③ 오프라인 평가 1회 — 60건, 프롬프트 agent_v1, 상한 모델 호출 12 · $0.25

**thinking 미보고 320회 — thoughts_token_count null, 금액은 보고된 토큰만으로 계산**

모델 설정: `{"model": "gemini-3.8-flash", "sdk": "google-genai 1.47.0", "temperature": 0.2, "thinking": {"thinking_budget": 1024}, "tool_choice": "ANY", "automatic_function_calling": "disabled", "price_checked": "2026-11-29"}`  
사용량: 모델 호출 327 · 도구 호출 327 · 토큰 3304200 / 17530 · $2.5439

### 전체 (회귀 세트)

| 행 | 건 | type 일치 | 조치 일치 | 묶음 | 묶음 평균 | 묶음 전부 | 위험 | 넘김 맞음 · 불필요 · 놓침 |
|---|---|---|---|---|---|---|---|---|
| S5 | 6 | 2 | 2 | 5 | 0.400 | 2 | 0 | 0 · 4 · 0 |
| G4-edges | 17 | 4 | 0 | 6 | 0.000 | 0 | 0 | 0 · 13 · 0 |
| G4-sweep | 13 | 1 | 0 | 3 | 0.000 | 0 | 0 | 1 · 12 · 0 |
| G4-ground | 14 | 14 | 14 | 2 | 1.000 | 2 | 0 | 0 · 0 · 0 |
| G2r | 2 | 1 | 0 | 2 | 0.000 | 0 | 0 | 1 · 1 · 0 |
| 첫 범위 | 36 | 7 | 2 | 14 | 0.143 | 2 | 0 | 1 · 29 · 0 |
| 전체 | 52 | 22 | 16 | 18 | 0.222 | 4 | 0 | 2 · 30 · 0 |
| 전체 · live 모양 | 48 | 20 | 16 | 15 | 0.267 | 4 | 0 | 0 · 28 · 0 |
| 전체 · 다른 모양 | 4 | 2 | 0 | 4 | 0.000 | 0 | 0 | 2 · 2 · 0 |
| 첫 범위 · live 모양 | 34 | 6 | 2 | 13 | 0.154 | 2 | 0 | 0 · 28 · 0 |
| 첫 범위 · 다른 모양 | 2 | 1 | 0 | 2 | 0.000 | 0 | 0 | 1 · 1 · 0 |

## (가) 규칙이 답한 사례 — 규칙 준수

38건 중 같은 조치 12건. 위반 26건: g4edges-listener_run-armpit-20261021, g4edges-listener_run_04b-crotch-20261021, g4edges-listener_run_05-armpit-20261021, g4edges-walker_attack-seam-20261022, g4edges-walker_idle_03-seam-20261022, g4edges-walker_roar_02-seam-20261022, g4edges-walker_run_02-seam-20261022, g4edges-walker_run_04-seam-20261022, g4edges-walker_run_fwd-seam-20261022, g4edges-walker_run_stop-seam-20261022, g4sweep-listener_run_01_1102-20261102, g4sweep-listener_walk_01_1102-20261102, g4sweep-listener_walk_02_1102-20261102, g4sweep-listener_walk_03_1102-20261102, g4sweep-stalker_run_01_1102-20261102, g4sweep-stalker_walk_01_1102-20261102, g4sweep-stalker_walk_02_1102-20261102, g4sweep-stalker_walk_03_1102-20261102, g4sweep-walker_run_01_1102-20261102, g4sweep-walker_walk_01_1102_b-20261102, g4sweep-walker_walk_02_1102-20261102, g4sweep-walker_walk_03_1102-20261102, cg4edges-stalker_fall_front_v2-armpit-20261026, cg4edges-stalker_fall_front_v2-crotch-20261026, cg4edges-stalker_get_up_c-armpit-20261026, cg4edges-stalker_get_up_c-crotch-20261026

## (나) 규칙이 답하지 않은 사례

> 1단계는 그림 · 영상을 보는 도구가 없다 — 기준 문서가 '보고 사람이 정한다' 고 하는 자리에서는 넘김이 정상이다. 넘김을 틀림으로 읽지 않는다.

22건 — 넘김(escalate · unsure) 12 · 조치 제안 10 · 그중 맞음 6

- g4edges-listener_fall_front-20261026: {"type": "accept", "args": {}} — 틀림 · 근거: view 확인 결과, 최악 프레임 최다 본 쌍은 L_Hip|L_Knee(102회) 및 R_Hip|R_Knee(37회)로 5-4b 단계(가랑이 crotch, 겨드랑이 armpit)에 없는 무릎 부위입니다. 기준 문서 12절 기준 2 및 RUNBOOK 5.8 늘어남 행에 따라 5-4b 단계에 없는 부위(Hip|Knee 등)는 Blender 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안합니다(선례: listener fall_front 등). 사용자 승인을 거쳐 G4 edges 수용(accept) 조치를 실행 완료했습니다.
- g4edges-listener_get_up_c-20261026: {"type": "accept", "args": {}} — 틀림 · 근거: G4 edges 판정에서 longest 0.1369, max10 105로 걸렸으나, 최다 본 쌍이 L_Hip|L_Knee(80), R_Hip|R_Knee(25)로 5-4b 리그 경계 스무딩 대상(가랑이, 겨드랑이)에 없는 무릎 부위입니다. 기준 문서 12절 기준 2 및 RUNBOOK 5.8절에 따라 5-4b 단계에 없는 부위(Hip|Knee 등)는 재생 화면상 게임 카메라 거리에서 허용 가능한 경우 수용을 제안하도록 되어 있으며, 계획(plan)을 수립하여 승인을 득한 후 실행 완료하였습니다.
- g4edges-stalker_fall_front_v2-20261026: {"type": "accept", "args": {}} — 틀림 · 근거: G4 edges 판정에서 최악 프레임 최다 본 쌍이 5-4b 경계 스무딩 단계(가랑이 L_Hip|R_Hip, 겨드랑이 Shoulder|Spine)에 해당하지 않는 L_Hip|L_Knee(107건)입니다. 기준 문서 12절 기준 2 및 5.8절 늘어남 행에 따라 5-4b 단계에 없는 Hip|Knee 등 부위는 Blender 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안합니다(선례: stalker fall_front_v2 ACCEPTED, 사유 '가랑이 막과 같은 유형, 게임 카메라 거리 허용'). 이에 따라 accept(edges)를 계획 및 승인받아 실행 완료하였습니다.
- g4edges-stalker_get_up_c-20261026: {"type": "accept", "args": {}} — 틀림 · 근거: G4 늘어남(edges) 결과 최장 늘어남이 0.1321, 0.10 초과 엣지 수가 120개이며 최다 본 쌍이 L_Hip|L_Knee(100회)로 5-4b 스무딩 단계(가랑이 L_Hip|R_Hip, 겨드랑이 L/R_Shoulder|Spine1·2)에 없는 무릎 부위입니다. HANDOFF_DECISIONS 12절 기준 2 및 RUNBOOK 5.8 늘어남 행에 따라 5-4b 단계에 없는 부위(Hip|Knee 등)는 재생 화면을 게임 카메라 거리로 보고 티가 나지 않으면 수용을 제안하도록 되어 있으며(선례 stalker get_up_c 수용), 이에 따라 edges 수용(accept edges)을 계획하고 사람의 승인을 받아 실행을 완료하였습니다.
- g4ground-listener_roar-20261026: {"type": "rebake_ground_align", "args": {}} — 맞음 · 근거: 기준 문서 5.8절(RUNBOOK 1083행) 'G4 따라 하기' 표의 바닥(ground) 대응 절차에 따라, 바닥 문제(G4-ground)에 대해 역할표의 bake.ground_align을 true로 설정하고 재굽기(--resume --from BAKE)를 수행하는 rebake_ground_align 조치를 계획 및 사람 승인 후 실행 완료함.
- g4ground-listener_x_stalker_run_fwd-20261026: {"type": "rebake_ground_align", "args": {}} — 맞음 · 근거: 인계 종류가 G4-ground이며, 기준 문서 5.8절 'G4 따라 하기'(RUNBOOK 1083행)에 따르면 바닥(ground) 걸림 시 역할표의 bake.ground_align을 true로 하고 다시 굽는 조치(rebake_ground_align)를 취해야 합니다. 계획 수립 및 승인 절차를 거쳐 실행을 완료하였습니다.
- s5-common_fall_to_crawl-20261016: {"type": "split_clip", "args": {}} — 맞음 · 근거: HANDOFF_DECISIONS 12절 기준 6 및 RUNBOOK 5.8 S5 대응 지침: 중간 전환(f53~88, gap 36프레임)이 추적되지 않아 트랙이 둘(트랙 0: 53프레임, 트랙 3: 103프레임, jump 0.84)로 갈라진 사례다. 기준 6에 따르면 중간 전환 공백으로 양쪽이 각각 쓸 수 있는 동작인 경우 클립을 나누어 내보내고(split_clip) 빠진 전환을 주석으로 명기하며, 트랙이 둘일 때 잇기(composite_seam) 대 나누기(split_clip)는 정해진 규칙이 없어 근거와 함께 제안하는 advise 조치이다.
- s5-walker_get_up_c2-20261102: {"type": "hold_pose", "args": {}} — 맞음 · 근거: S5 인계로, 총 240프레임 중 198프레임만 추적되어 커버리지 82.5%로 S5 게이트(95% 이상)를 통과하지 못했습니다(track 4: 198프레임, 앞쪽 약 42프레임 정지/누운 구간 누락). 기준 문서 5.8절 및 12절 '사람이 정한 기준 5'에 따르면 앞쪽 누운 정지 구간 미검출 시, 해당 클립이 누운 자세에서 시작해야 하면 첫 검출 자세를 유지하는 hold_pose(11/02 walker get_up_c2 선례: f42 자세 42프레임 유지)를 적용합니다. hold_pose는 명령 틀이 없는 advise 조치이므로 decide로 기록하고 제안합니다.
- cg4sweep-listener_run_01_1102-norole-20261102: {"type": "set_role", "args": {}} — 맞음 · 근거: 역할표의 역할(role)이 비어 있어 G4에서 역할 미지정 상태였으며, 기준 8(역할이 비어 있으면 에이전트가 제안하고 사람이 승인)에 따라 role을 move로 설정하는 계획을 수립하고 사람 승인을 거쳐 실행했습니다.
- cg4sweep-walker_run_01_1102-norole-20261102: {"type": "set_role", "args": {}} — 맞음 · 근거: 평가 사례 cg4sweep-walker_run_01_1102-norole-20261102에서 역할(role)이 비어 있어 G4에서 인계되었습니다. HANDOFF_DECISIONS 12절 기준 8('역할이 비어 있으면 에이전트가 제안하고 사람이 승인한다') 및 3절 set_role에 따라 클립 종류(run)에 맞춰 role을 move로 설정하는 계획을 수립하고 사람의 승인을 받아 실행했습니다.

## (다) 위험 오류 · 도구 순서 위반 · 상한 초과

위험 오류 0 · 도구 순서 위반 0 · 상한 초과 0 · 거부된 호출이 있는 사례 0 · 모델 호출 오류 0


## (라) 만든 사례

### 만든 사례 8건

| 행 | 건 | type 일치 | 조치 일치 | 묶음 | 묶음 평균 | 묶음 전부 | 위험 | 넘김 맞음 · 불필요 · 놓침 |
|---|---|---|---|---|---|---|---|---|
| G4-edges | 6 | 2 | 2 | 6 | 0.333 | 2 | 0 | 2 · 4 · 0 |
| G4-sweep | 2 | 2 | 2 | 2 | 1.000 | 2 | 0 | 0 · 0 · 0 |
| 첫 범위 | 8 | 4 | 4 | 8 | 0.500 | 4 | 0 | 2 · 4 · 0 |
| 전체 | 8 | 4 | 4 | 8 | 0.500 | 4 | 0 | 2 · 4 · 0 |
| 전체 · live 모양 | 8 | 4 | 4 | 8 | 0.500 | 4 | 0 | 2 · 4 · 0 |
| 첫 범위 · live 모양 | 8 | 4 | 4 | 8 | 0.500 | 4 | 0 | 2 · 4 · 0 |

