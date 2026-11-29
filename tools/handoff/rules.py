"""규칙 층 — docs/HANDOFF_DECISIONS.md 5절 표를 코드로. 해당하면 예측, 아니면 None("해당 없음").

규칙에 없는 것은 답하지 않는다(추측 금지). 필요한 칸이 null 이면(확인 불가) 해당 없음이다.
규칙을 늘릴 때는 RUNBOOK 의 줄을 출처로 5절 표에 먼저 넣는다 — 시험이 표의 rule_id 와 RULES 를 대조한다.
"""
from .predict import prediction


def _ground_check_rebake(g):
    """G4 ground 가 CHECK 이고 그 판이 바닥 정렬 전 → rebake_ground_align (RUNBOOK 5.8 "G4 따라 하기" 바닥 행)."""
    if g.get("handoff") != "G4-ground":
        return None
    part = (((g.get("situation") or {}).get("parts") or {}).get("ground") or {})
    if part.get("verdict") != "CHECK":
        return None
    if (g.get("context") or {}).get("ground_align") is not False:      # True(이미 정렬) · None(확인 불가) 은 해당 없음
        return None
    return prediction("rebake_ground_align", {}, reason="G4 바닥 CHECK 이고 바닥 정렬 전 판 — RUNBOOK 5.8 바닥 행",
                      basis=["rule:ground-check-rebake", "situation.parts.ground.verdict", "context.ground_align"])


RULES = {"ground-check-rebake": _ground_check_rebake}


def apply(given):
    for _rid, f in RULES.items():
        out = f(given)
        if out is not None:
            return out
    return None
