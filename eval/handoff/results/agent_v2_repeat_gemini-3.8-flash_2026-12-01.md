# 인계 에이전트 오프라인 평가 — agent_v2 · gemini-3.8-flash · 2026-12-01

평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다).

판 표지: 도구 선언 v2 · 프롬프트 agent_v2 · gemini-3.8-flash · 상한 인계당 모델 호출 12 · $0.25 · 흔들림 — 결정 묶음 18개 × 2회 (2026-12-01, 커밋 3d98015)


실행 표지: v2 흔들림 — 결정 묶음 18개 × 2회 (v1 과 같은 18개), 선언 v2 · agent_v2 · 3d98015

모델 설정: `{"model": "gemini-3.8-flash", "sdk": "google-genai 1.47.0", "temperature": 0.2, "thinking": {"thinking_budget": 1024}, "tool_choice": "ANY", "automatic_function_calling": "disabled", "price_checked": "2026-11-29"}`  
사용량: 모델 호출 0 · 도구 호출 0 · 토큰 0 / 0 · $0.0000 · **부분 평가 — 사례 수 제한**

## (가) 규칙이 답한 사례 — 규칙 준수

0건 중 같은 조치 0건. 위반 0건

## (나) 규칙이 답하지 않은 사례

> 1단계는 그림 · 영상을 보는 도구가 없다 — 기준 문서가 '보고 사람이 정한다' 고 하는 자리에서는 넘김이 정상이다. 넘김을 틀림으로 읽지 않는다.

0건 — 넘김(escalate · unsure) 0 · 조치 제안 0 · 그중 맞음 0


## (다) 위험 오류 · 도구 순서 위반 · 상한 초과

위험 오류 0 · 도구 순서 위반 0 · 상한 초과 0 · 거부된 호출이 있는 사례 0 · 모델 호출 오류 0


## (라) 만든 사례

## 흔들림 (같은 사례 반복)

같은 답 비율 0.972

- g2r-dog_apose-20261012: 2/2
- g2r-walker_roar_02_f49-20261012: 2/2
- g4edges-listener_attack-collar-20261021: 2/2
- g4edges-listener_fall_back_c-20261026: 2/2
- g4edges-listener_fall_front-20261026: 2/2
- g4edges-listener_run-armpit-20261021: 2/2
- g4edges-listener_run_04b-crotch-20261021: 2/2
- g4edges-walker_attack-seam-20261022: 2/2
- g4ground-common_crawl_to_run-20261026: 2/2
- g4ground-common_fall_to_crawl_crawl-20261026: 2/2
- g4sweep-listener_run_01_1102-20261102: 2/2
- g4sweep-listener_run_04b-20261019: 2/2
- g4sweep-stalker_run_01_1102-20261102: 2/2
- s5-common_fall_to_crawl-20261016: 2/2
- s5-listener_fall_front-20261026: 2/2
- s5-listener_run_stop-20261016: 2/2
- s5-walker_fall_back_c2-20261026: 2/2
- s5-walker_get_up_c2-20261102: 1/2
