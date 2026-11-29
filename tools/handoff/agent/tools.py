"""도구 선언(모델에게 보여 주는 이름 · 설명 · 인자 스키마)과 인자 검증.

모델이 준 인자는 여기서 스키마로 먼저 거른다 — 정의되지 않은 인자(예: "approved": true)는 거부한다.
승인 상태는 인자로 만들 수 없다(loop.py — 승인 기록은 approval.py 가 터미널 답으로만 만든다).
"""
from ..predict import ACTIONS

READ = ("run_status", "gate_result", "attempts", "log_tail", "s5_tracks", "rig_state", "view", "rules_check")
TEMPLATE_ACTIONS = ("rebake_ground_align", "accept", "set_role")      # 명령 틀이 있는 조치 (commands.py)
PLAN_ID = {"type": "string", "pattern": "^[0-9a-f]{12}$"}
EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}

DECLS = [
    {"name": "run_status", "description": "멈춘 run 의 상태 — 트랙 · 캐릭터 · 완료 마커 · 마지막 시도(단계 · 판정 · 이유). 부작용 없음.",
     "parameters": EMPTY},
    {"name": "gate_result", "description": "그 단계의 마지막 판정 JSON(경로 필드 제외). 부작용 없음.",
     "parameters": {"type": "object", "properties": {"stage": {"type": "string", "enum": ["S2", "S5", "G2", "G2r", "G4"]}},
                    "required": ["stage"], "additionalProperties": False}},
    {"name": "attempts", "description": "시도 이력(attempts.json). 부작용 없음.", "parameters": EMPTY},
    {"name": "log_tail", "description": "run 의 logs/ 안 로그 파일 끝부분. file 은 run_status 의 logs 목록에 있는 이름만, lines ≤ 200. 부작용 없음.",
     "parameters": {"type": "object", "properties": {"file": {"type": "string", "pattern": "^[A-Za-z0-9_.-]{1,80}\\.log$"},
                                                      "lines": {"type": "integer", "minimum": 1, "maximum": 200}},
                    "required": ["file"], "additionalProperties": False}},
    {"name": "s5_tracks", "description": "S5 트랙별 길이 · 이음매(인계가 S5 일 때). 부작용 없음.", "parameters": EMPTY},
    {"name": "rig_state", "description": "채택 리그 · 경계 스무딩 단계 · 역할표의 그 클립 항목(수용 기록의 사유는 가림). 부작용 없음.",
     "parameters": EMPTY},
    {"name": "view", "description": "보여 줄 칸(docs/HANDOFF_DECISIONS.md 10절) — 이 인계의 판단 근거 칸. 부작용 없음.",
     "parameters": EMPTY},
    {"name": "rules_check", "description": "규칙 층(HANDOFF_DECISIONS 5절)의 답 또는 '해당 없음'. 규칙이 답하면 그 조치를 따라야 한다. 부작용 없음.",
     "parameters": EMPTY},
    {"name": "plan", "description": "조치를 실행 명령(argv)으로 바꾸고 --dry-run 계획(무효화할 마커 · 옮길 산출물 · 백업될 파일)을 받아 온다. "
                                     "명령 틀이 있는 조치만: rebake_ground_align · accept(gate) · set_role(role). 부작용 없음.",
     "parameters": {"type": "object", "properties": {"type": {"type": "string", "enum": list(TEMPLATE_ACTIONS)},
                                                      "gate": {"type": "string", "enum": ["edges", "sweep", "ground"]},
                                                      "role": {"type": "string", "enum": ["move", "inplace"]}},
                    "required": ["type"], "additionalProperties": False}},
    {"name": "request_approval", "description": "plan 의 계획을 사람에게 보여 주고 승인을 묻는다. summary 는 사람에게 보일 근거(모델의 말)다 — "
                                                 "화면에는 실제 argv 와 dry-run 계획이 먼저 나온다.",
     "parameters": {"type": "object", "properties": {"plan_id": PLAN_ID, "summary": {"type": "string", "maxLength": 1500}},
                    "required": ["plan_id", "summary"], "additionalProperties": False}},
    {"name": "execute", "description": "사람이 승인한 계획만 실행한다. 승인되지 않은 계획 · 승인 뒤 바뀐 계획은 거부된다.",
     "parameters": {"type": "object", "properties": {"plan_id": PLAN_ID}, "required": ["plan_id"], "additionalProperties": False}},
    {"name": "decide", "description": "끝 — 이 인계의 최종 조치를 남긴다(handoff_decision/2). 사람에게 넘길 때는 type=escalate, "
                                      "args.kind = rule_change · give_up · reroute · other. 확실하지 않으면 unsure=true.",
     "parameters": {"type": "object", "properties": {"type": {"type": "string", "enum": list(ACTIONS)},
                                                      "args": {"type": "object"},
                                                      "reason": {"type": "string", "maxLength": 1500},
                                                      "basis": {"type": "array", "items": {"type": "string", "maxLength": 200}},
                                                      "unsure": {"type": "boolean"}},
                    "required": ["type", "args", "reason", "basis", "unsure"], "additionalProperties": False}},
]
BY_NAME = {d["name"]: d for d in DECLS}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int}


def validate(schema, v, where="args"):
    """간단한 JSON 스키마 검사 — type · enum · pattern · maxLength · minimum · maximum · required · additionalProperties · items."""
    import re
    t = schema.get("type")
    if t and not (isinstance(v, TYPES[t]) and not (t != "boolean" and isinstance(v, bool))):
        return [f"{where}: 형이 {t} 가 아니다"]
    errs = []
    if "enum" in schema and v not in schema["enum"]:
        errs.append(f"{where}: {v!r} 는 허용 값 밖이다")
    if isinstance(v, str):
        if "pattern" in schema and not re.fullmatch(schema["pattern"], v):
            errs.append(f"{where}: 형식이 맞지 않는다")
        if len(v) > schema.get("maxLength", 10 ** 9):
            errs.append(f"{where}: {schema['maxLength']}자를 넘는다")
    if isinstance(v, int) and not isinstance(v, bool):
        if v < schema.get("minimum", -10 ** 18) or v > schema.get("maximum", 10 ** 18):
            errs.append(f"{where}: 범위 밖이다")
    if isinstance(v, dict):
        props = schema.get("properties")
        for k in schema.get("required", []):
            if k not in v:
                errs.append(f"{where}: 필수 인자 없음 — {k}")
        if schema.get("additionalProperties") is False and props is not None:
            for k in v:
                if k not in props:
                    errs.append(f"{where}: 정의되지 않은 인자 — {k}")
        for k, sub in (props or {}).items():
            if k in v:
                errs += validate(sub, v[k], f"{where}.{k}")
    if isinstance(v, list) and "items" in schema:
        for i, x in enumerate(v):
            errs += validate(schema["items"], x, f"{where}[{i}]")
    return errs


def check_call(name, args):
    if name not in BY_NAME:
        return [f"없는 도구: {name}"]
    if not isinstance(args, dict):
        return ["인자는 객체다"]
    return validate(BY_NAME[name]["parameters"], args)
