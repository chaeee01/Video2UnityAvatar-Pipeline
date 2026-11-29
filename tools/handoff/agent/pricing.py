"""모델 단가 — USD / 100만 토큰, 출력은 thinking 포함. 출처: https://aistudio.google.com/docs/pricing (2026-11-29 조회, Standard 유료 등급).

값을 바꿀 때는 조회 날짜와 함께 바꾼다. 표에 없는 모델은 금액 상한을 걸 수 없으므로 실행하지 않는다.
"""
CHECKED = "2026-11-29"
URL = "https://aistudio.google.com/docs/pricing"
# 모델 → [(이 날짜까지(포함), 입력, 출력), …] — 날짜 순
PRICES = {
    "gemini-3.8-flash": [("2026-12-31", 0.75, 3.75), ("9999-12-31", 1.50, 7.50)],
    "gemini-3.6-flash": [("2026-12-31", 0.75, 3.75), ("9999-12-31", 1.50, 7.50)],
    "gemini-3.5-flash-lite": [("9999-12-31", 0.30, 2.50)],
}


def price(model, day):
    """(입력, 출력) USD / 100만 토큰. day = 'YYYY-MM-DD'. 표에 없으면 KeyError."""
    for until, pin, pout in PRICES[model]:
        if day <= until:
            return pin, pout
    raise KeyError(model)


def cost(model_price, input_tokens, output_tokens):
    pin, pout = model_price
    return input_tokens / 1e6 * pin + output_tokens / 1e6 * pout
