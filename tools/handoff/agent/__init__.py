"""인계 처리 에이전트 1단계 — LLM 이 운전하고, 규칙 층 · 조회 · 계획은 도구, 실행은 사람 승인 뒤 명령 틀로만.

설계 · 사용법: docs/HANDOFF_AGENT.md. 실행은 scripts/orchestrate.py(+ 역할표 도구 accept_clip.py · set_clip_option.py)로만,
합격 판정은 게이트만 한다. 이 패키지는 오케스트레이터 · 게이트 · 평가 세트를 고치지 않는다.
"""
