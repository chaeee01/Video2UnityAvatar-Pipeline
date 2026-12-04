"""2차 실험 단가 — USD / 100만 토큰. 에이전트의 tools/handoff/agent/pricing.py 는 고치지 않고 여기에 따로 둔다.

Gemini: https://aistudio.google.com/docs/pricing (ai.google.dev/gemini-api/docs/pricing 에서 넘어감), 2026-12-04 확인, Standard 유료 등급.
Claude: https://platform.claude.com/docs/en/about-claude/pricing, 2026-12-04 확인. 캐시 쓰기(5분) 1.25배, 캐시 읽기는 표의 값.
"""
CHECKED = "2026-12-04"
SOURCES = {"gemini": "https://aistudio.google.com/docs/pricing", "claude": "https://platform.claude.com/docs/en/about-claude/pricing"}
# 모델 → (입력, 출력(thinking 포함), 캐시 읽기, 캐시 쓰기 배수)
PRICES = {
    "gemini-3.8-flash": (0.75, 3.75, None, None),        # 2026-12-31 까지
    "gemini-4-neon": (3.00, 15.00, None, None),
    "claude-fable-5-2": (8.00, 40.00, 0.20, 1.25),
    "claude-opus-5-5": (4.00, 20.00, 0.20, 1.25),
}


def cost(model, inp, out, cache_read=0, cache_write=0):
    pin, pout, cr, cw = PRICES[model]
    c = inp * pin / 1e6 + out * pout / 1e6
    if cache_read:
        c += cache_read * cr / 1e6
    if cache_write:
        c += cache_write * pin * cw / 1e6
    return c
