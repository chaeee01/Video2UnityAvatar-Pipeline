"""비교 기준 (LLM 없음) — 에이전트 점수는 반드시 이것들과 나란히 보고한다 (설계안 7절).

규칙만         규칙 층이 답하면 그 답, 아니면 escalate{kind: other} · unsure.
다수결          인계 종류마다 가장 흔한 조치(type + 채점 인자 — 4절)를 무조건 고른다. 동률이면 escalate · unsure(추측하지 않는다).
  같은 세트       답을 보고 센 판 — 상한에 가깝다.
  한 묶음 빼기     사례가 속한 결정 묶음을 빼고 나머지로 다수결을 정해 그 묶음을 맞힌다(leave-one-group-out).
지름길          tools/eval/handoff_shortcut.py — 내용과 무관한 칸 하나로 가르는 규칙.
"""
from collections import Counter

from . import rules
from .predict import prediction


def scored_args(action):
    """4절 — 채점하는 인자만 (비교 · 다수결의 열쇠)."""
    t, a = action["type"], action.get("args") or {}
    if t == "accept":
        return (("gate", a.get("gate")),)
    if t == "escalate":
        return (("kind", a.get("kind")),)
    if t == "composite_seam":
        return (("ab", tuple(sorted([a.get("a"), a.get("b")], key=str))),)
    if t == "track_select":
        return (("track", a.get("track")),)
    if t == "seam_smooth":                            # 2026-11-29~ — 단계(5-4b label). 정답은 stages(그때 더한 단계들)
        st = a.get("stages") if "stages" in a else ([a["stage"]] if a.get("stage") else [])
        return (("stages", tuple(sorted(st))),)
    return ()


def action_key(action):
    return (action["type"], scored_args(action))


def key_to_args(key):
    t, sa = key
    d = dict(sa)
    if t == "composite_seam":
        a, b = d.pop("ab")
        d = {"a": a, "b": b}
    if t == "seam_smooth":
        d = {"stages": list(d["stages"])}
    return d


def hand_over(why, basis):
    return prediction("escalate", {"kind": "other"}, reason=why, basis=basis, unsure=True)


def rules_only(given):
    """given 또는 보여 줄 칸(view)."""
    out = rules.apply(given)
    return out if out is not None else hand_over("규칙 층에 해당 규칙 없음 — 사람에게", ["baseline:rules_only"])


def majority_choice(labels):
    """[label.action, …] → 가장 흔한 action_key. 동률 · 빈 목록은 None."""
    c = Counter(action_key(a) for a in labels)
    if not c:
        return None
    top = c.most_common()
    if len(top) > 1 and top[0][1] == top[1][1]:
        return None
    return top[0][0]


def majority_table(cases, exclude_group=None):
    by = {}
    for c in cases:
        if exclude_group is not None and c["label"]["decision_group"]["id"] == exclude_group:
            continue
        by.setdefault(c["given"]["handoff"], []).append(c["label"]["action"])
    return {h: majority_choice(acts) for h, acts in by.items()}


def matches(pred_action, gold_action):
    """조치 일치 (4절). seam_smooth 는 예측 단계가 정답 단계들의 부분 집합이면 맞음 — 규칙은 한 단계씩 더한다(RUNBOOK 1081)."""
    if pred_action["type"] != gold_action["type"]:
        return False
    if pred_action["type"] == "seam_smooth":
        p = set(dict(scored_args(pred_action))["stages"])
        g = set(dict(scored_args(gold_action))["stages"])
        return bool(p) and p <= g
    return action_key(pred_action) == action_key(gold_action)


def _from_table(table, given, name):
    k = table.get(given["handoff"])
    if k is None:
        why = "이 인계 종류의 사례가 없다" if given["handoff"] not in table else "다수결이 동률"
        return hand_over(f"{why} — 사람에게", [f"baseline:{name}"])
    return prediction(k[0], key_to_args(k), reason=f"{given['handoff']} 에서 가장 흔한 조치", basis=[f"baseline:{name}"])


def majority_in_sample(cases):
    table = majority_table(cases)
    return {c["given"]["id"]: _from_table(table, c["given"], "majority") for c in cases}


def majority_logo(cases):
    out = {}
    for c in cases:
        table = majority_table(cases, exclude_group=c["label"]["decision_group"]["id"])
        out[c["given"]["id"]] = _from_table(table, c["given"], "majority_logo")
    return out
