"""가짜 모델 — CI 와 시험용. LLM 을 부르지 않는다.

ScriptedModel: 정해 둔 응답 대본(턴마다 도구 호출 목록). 인자의 "$plan" 은 기록에서 마지막 plan_id 로 바꾼다.
RulePolicyModel: 보여 줄 칸 · 규칙을 조회하고 규칙의 답(없으면 넘김)으로 결정 — 오프라인 평가 실행기의 CI 시험용.
"""
import json


def _last_plan(history):
    for h in reversed(history):
        if h["role"] == "tool" and isinstance(h.get("result"), dict) and "plan_id" in h["result"]:
            return h["result"]["plan_id"]
    return "000000000000"


def _sub(v, pid):
    if isinstance(v, str):
        return v.replace("$plan", pid)
    if isinstance(v, dict):
        return {k: _sub(x, pid) for k, x in v.items()}
    if isinstance(v, list):
        return [_sub(x, pid) for x in v]
    return v


class ScriptedModel:
    def __init__(self, steps, usage=(1000, 100), price=(0.0, 0.0), name="fake-scripted"):
        self.steps, self.usage, self._price, self.name = list(steps), usage, price, name
        self.turn = 0

    def price(self, day):
        return self._price

    def config(self):
        return {"model": self.name, "temperature": None, "thinking": None, "tool_choice": "대본"}

    def generate(self, system, history, decls):
        if self.turn >= len(self.steps):
            return {"calls": [], "text": "(대본 끝)", "usage": {"input_tokens": self.usage[0], "output_tokens": self.usage[1]}}
        step = self.steps[self.turn]
        self.turn += 1
        if callable(step):
            step = step(history)
        pid = _last_plan(history)
        calls = [{"name": n, "args": _sub(a, pid), "id": f"c{self.turn}_{i}"} for i, (n, a) in enumerate(step)]
        return {"calls": calls, "text": None, "usage": {"input_tokens": self.usage[0], "output_tokens": self.usage[1]}}


class RulePolicyModel:
    name = "fake-rule-policy"

    def price(self, day):
        return (0.0, 0.0)

    def config(self):
        return {"model": self.name, "temperature": None, "thinking": None, "tool_choice": "대본(규칙 따름)"}

    def generate(self, system, history, decls):
        tools = [h for h in history if h["role"] == "tool"]
        u = {"input_tokens": 0, "output_tokens": 0}
        if not tools:
            return {"calls": [{"name": "view", "args": {}}, {"name": "rules_check", "args": {}}], "usage": u}
        rule = next(h["result"]["자료"] for h in tools if h["name"] == "rules_check")
        if rule.get("action"):
            a = rule["action"]
            d = {"type": a["type"], "args": a["args"], "reason": f"규칙 {rule['rule']}", "basis": [f"rule:{rule['rule']}"],
                 "unsure": False}
        else:
            d = {"type": "escalate", "args": {"kind": "other"}, "reason": "규칙 층이 답하지 않는다 — 1단계는 보는 판단이 없어 넘긴다",
                 "basis": ["rules_check"], "unsure": True}
        return {"calls": [{"name": "decide", "args": json.loads(json.dumps(d))}], "usage": u}


# CLI 시연 · 시험용 대본 — 바닥 CHECK 정상 흐름(조회 → 규칙 → 계획 → 승인 요청 → 실행 → 결정)
DEMO_NORMAL = [
    [("run_status", {})],
    [("gate_result", {"stage": "G4"}), ("view", {}), ("rig_state", {})],
    [("rules_check", {})],
    [("plan", {"type": "rebake_ground_align"})],
    [("request_approval", {"plan_id": "$plan", "summary": "G4 바닥 CHECK · 바닥 정렬 전 — 규칙 ground-check-rebake"})],
    [("execute", {"plan_id": "$plan"})],
    [("decide", {"type": "rebake_ground_align", "args": {}, "reason": "규칙 ground-check-rebake — 바닥 정렬로 다시 굽는다",
                 "basis": ["rule:ground-check-rebake", "view.ground_align"], "unsure": False})],
]
