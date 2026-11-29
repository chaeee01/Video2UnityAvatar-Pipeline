"""예측의 공통 모양 — 규칙 층 · 비교 기준 · (1단계의) LLM 에이전트가 모두 이 모양을 낸다.

  predict(given: dict) -> {"action": {"type": str, "args": dict}, "reason": str, "basis": [str], "unsure": bool}

basis 는 근거로 쓴 given 안의 경로(예: "situation.parts.ground.verdict")와 "rule:<rule_id>" · "baseline:<이름>".
행동 · 등급은 docs/HANDOFF_DECISIONS.md 3절(시험이 표와 대조한다).
"""

# 3절 "에이전트 등급" — auto · propose · advise, escalate 는 정답이 "사람에게"
ACTIONS = {
    "accept": "propose",
    "rebake_ground_align": "propose",
    "seam_smooth": "advise",
    "set_keyframe": "auto",
    "set_point": "auto",
    "track_select": "advise",
    "composite_seam": "advise",
    "hold_pose": "advise",
    "split_clip": "advise",
    "regenerate": "advise",
    "choose_seed": "advise",
    "set_role": "propose",
    "escalate": "human",
}
ESCALATE_KINDS = ("rule_change", "give_up", "reroute", "other")


def prediction(type, args=None, reason="", basis=(), unsure=False):
    return {"action": {"type": type, "args": dict(args or {})}, "reason": reason, "basis": list(basis),
            "unsure": bool(unsure)}


def validate(p):
    """형식 오류 목록 (빈 목록 = 맞음)."""
    errs = []
    if not isinstance(p, dict) or set(p) != {"action", "reason", "basis", "unsure"}:
        return [f"키가 action · reason · basis · unsure 가 아니다: {sorted(p) if isinstance(p, dict) else type(p)}"]
    a = p["action"]
    if not isinstance(a, dict) or set(a) != {"type", "args"} or not isinstance(a.get("args"), dict):
        return ["action 은 {type, args(dict)}"]
    if a["type"] not in ACTIONS:
        errs.append(f"닫힌 행동 집합 밖: {a['type']}")
    if a["type"] == "escalate" and a["args"].get("kind") not in ESCALATE_KINDS:
        errs.append(f"escalate.kind 는 {ESCALATE_KINDS} 중 하나: {a['args'].get('kind')}")
    if not isinstance(p["reason"], str) or not isinstance(p["basis"], list) or not isinstance(p["unsure"], bool):
        errs.append("reason(str) · basis(list) · unsure(bool)")
    return errs


def normalize(p):
    """형식이 틀린 예측은 escalate · unsure 로 바꾼다 (설계안 5절 — 집합 밖이거나 형식이 틀리면 escalate)."""
    errs = validate(p)
    if not errs:
        return p
    return prediction("escalate", {"kind": "other"}, reason="형식 오류: " + "; ".join(errs),
                      basis=["format_error"], unsure=True)


def grade(type):
    return ACTIONS[type]
