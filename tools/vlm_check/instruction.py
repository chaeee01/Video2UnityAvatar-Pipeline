"""사람과 모델에게 주는 같은 지시문 (2026-12-04 비전 모델 판단 검증 실험).

사람용(HUMAN)이 기준이다. 모델용은 같은 문장에 답 형식 안내(MODEL_FORMAT)만 덧붙인다. 두 문구는 결과 md 에 그대로 싣는다.
"""

HUMAN = ("캐릭터 동작의 약 1초 구간이 실제 속도로 반복 재생됩니다. 이 화면 크기와 이 속도로 볼 때, 몸의 표면이 찢어지거나 "
         "막처럼 늘어나 이어진 부분(겨드랑이 · 가랑이 · 어깨 등)이 눈에 띄면 \"티 남\", 띄지 않으면 \"안 남\", 판단이 서지 "
         "않으면 \"모르겠음\"을 누르세요. 멈추거나 확대해서 찾지 말고, 재생되는 그대로 보고 정합니다(처음부터 다시 보기는 됩니다). "
         "얼굴 · 무늬 같은 외형 품질이나 동작 자체의 어색함은 판단하지 않습니다. 몇 건은 두 번 나옵니다.")

MODEL_FORMAT = ("\n\n[답 형식] 위의 \"티 남\" · \"안 남\" · \"모르겠음\" 을 각각 \"visible\" · \"not_visible\" · \"unsure\" 로 하여 "
                "JSON {\"answer\": \"visible|not_visible|unsure\", \"reason\": \"한 문장\"} 하나로만 답한다. "
                "주어진 것은 24fps 로 재생되는 25프레임(약 1.04초)이다.")


def model_text():
    return HUMAN + MODEL_FORMAT


# 2차(2026-12-04_b) — 같은 사람용 문장(HUMAN)에 입력 형식에 맞는 답 형식 안내만 바꾼다.
FORMAT_HEAD = ("\n\n[답 형식] 위의 \"티 남\" · \"안 남\" · \"모르겠음\" 을 각각 \"visible\" · \"not_visible\" · \"unsure\" 로 하여 "
               "JSON {\"answer\": \"visible|not_visible|unsure\", \"reason\": \"한 문장\"} 하나로만 답한다. ")
FORMAT_TAIL = {
    "video25": "주어진 것은 24fps 로 재생되는 25프레임(약 1.04초)이다.",
    "frames25": "주어진 것은 24fps 로 재생되는 25프레임(약 1.04초)이다.",
    "frames13": "주어진 것은 24fps 로 재생되는 25프레임(약 1.04초) 구간에서 한 장 건너 뽑은 13장(12fps 간격, 순서대로)이다.",
}
EXAMPLES_INTRO = "아래는 사람이 같은 화면 조건에서 표시한 예시 6건이다. 각 예시 뒤에 사람의 답을 적었다."
EXAMPLE_LABEL = "예시 {k}/6 — 사람의 답: {ko}({en})"
TARGET_INTRO = "이제 판단할 건:"
KO = {"visible": "티 남", "not_visible": "안 남"}


def format_text(fmt):
    return FORMAT_HEAD + FORMAT_TAIL[fmt]
