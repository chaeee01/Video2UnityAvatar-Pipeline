"""인계 처리 에이전트 (설계: docs/HANDOFF_AGENT_DESIGN.md, 형식: docs/HANDOFF_DECISIONS.md).

0단계(2026-11-29~): 상황 묶음(situation) · 규칙 층(rules) · 예측 형식(predict) · 비교 기준(baselines). LLM 호출 없음.
오케스트레이터(scripts/)는 이 패키지를 가져오지 않는다 — 의존은 이쪽에서 오케스트레이터의 기록 파일로만 향한다.
"""
