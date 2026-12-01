"""승인된 대기 계획 실행 — HTTP 승인 창구(설계 B)의 실행 경로. 에이전트 루프 밖에서 저장된 계획 하나만 실행한다.

루프(loop.py)는 실제 실행에 터미널 승인만 받는다. 이 모듈은 그 규칙을 바꾸지 않고, 비대화형 루프가 남긴 승인 대기 파일
(approval.PendingApprover — run/handoff/pending_*.json)을 계약으로 삼아 따로 실행한다. 명령줄 입구는 두지 않는다 —
실행 입구는 HTTP 층 하나다(2단계).

승인은 인자(GrantedApproval)로만 받는다. 이 모듈은 승인을 만들지 않는다 — 없거나 형식이 틀리면 실행 0.
검사 순서(하나라도 걸리면 아무것도 실행하지 않는다):
  ① 이미 쓴 대기 파일인가 ② 승인 인자 ③ 대기 파일 해시 재계산(= 저장 해시 = 승인 해시)
  ④ world.steps() 재생성 해시 대조(명령 틀 · 인자 재검증) ⑤ run 상태 지문 대조(계획 시점 ↔ 지금)
  ⑥ check_executable(실제 데이터 거부) · precheck(실행용 인터프리터 모듈) ⑦ 대기 파일 사용 표지(O_EXCL — 한 번만)
그다음 단계 실행(오케스트레이터 단계는 종료 코드 0 · 2, 역할표 도구 단계는 0 만 통과 — 인자 해석 오류가 2 다) → after() → 새 결정 기록(대기 때 기록은 덮지 않는다). 되돌리기는 하지 않는다.
"""
import hashlib
import json
import os
import re
import shlex
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from ..predict import prediction
from . import record as RC
from .approval import plan_hash
from .redact import Redactor
from .world import WorldError

CHANNELS = ("http",)
ROLE_TOOLS = ("set_clip_option.py", "accept_clip.py")      # 역할표를 바꾸는 단계 — 뒤 단계가 멈춰도 되돌리지 않는다
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
OUT_TAIL = 1500


@dataclass(frozen=True)
class GrantedApproval:
    """사람이 준 승인 — 호출하는 쪽(HTTP 층)이 사람의 요청을 확인한 뒤 만든다. 이 모듈 안에서는 만들지 않는다."""
    by: str           # 승인한 사람 표시 (예: user)
    at: str           # ISO 시각
    channel: str      # 창구 — http
    plan_id: str
    plan_hash: str

    def as_dict(self):
        return asdict(self)


def _passing(script):
    """그 단계를 통과로 보는 종료 코드. 역할표 도구는 의도한 종료가 0 · 1 뿐이고 2 는 명령줄 인자 해석 오류다 —
    역할표를 못 고친 채 오케스트레이터로 넘어가지 않는다. 오케스트레이터의 2 는 사람 개입(EXIT_HUMAN · 게이트 CHECK)이라 판정은 뒤에서 읽는다."""
    return (0,) if script in ROLE_TOOLS else (0, 2)


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def run_fingerprint(world):
    """run 상태 지문 — run.json · attempts.json · done/ 목록 · 그 캐릭터의 clip_roles.json. 계획 시점과 승인 시점을 대조한다."""
    run = world.run_dir
    done = run / "done"
    names = sorted(p.name for p in done.iterdir()) if done.is_dir() else []
    roles = world.data / "06_rig" / world.character / "clip_roles.json" if world.character else None
    parts = {"run.json": _sha(run / "run.json"), "attempts.json": _sha(run / "attempts.json"),
             "done": hashlib.sha256("\n".join(names).encode()).hexdigest(),
             "clip_roles.json": _sha(roles) if roles else None}
    return {"parts": parts, "digest": hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()}


def fingerprint_diff(expected, current):
    """다른 부분 이름 목록 (빈 목록 = 같다). expected 가 형식에 맞지 않으면 전부 다르다고 본다."""
    if not isinstance(expected, dict) or not isinstance(expected.get("parts"), dict):
        return sorted(current["parts"])
    return sorted(k for k in current["parts"] if expected["parts"].get(k) != current["parts"][k])


def consumed_marker(pending_path):
    p = Path(pending_path)
    return p.with_name(p.name + ".consumed")


def _g4_count(world):
    hist = json.loads((world.run_dir / "attempts.json").read_text())
    return sum(1 for h in hist if h.get("stage") == "G4")


def _before_verdict(given):
    return (given or {}).get("situation", {}).get("parts", {}).get(((given or {}).get("handoff") or "")[3:], {}).get("verdict")


def _approval_errors(approval, pending):
    if not isinstance(approval, GrantedApproval):
        return ["승인 인자가 없다 — 사람 승인 없이는 실행하지 않는다"]
    errs = []
    if approval.channel not in CHANNELS:
        errs.append(f"승인 창구가 {CHANNELS} 가 아니다: {approval.channel!r}")
    for k in ("by", "at"):
        if not isinstance(getattr(approval, k), str) or not getattr(approval, k).strip():
            errs.append(f"승인의 {k} 가 비었다")
    if not isinstance(approval.plan_hash, str) or not HASH_RE.match(approval.plan_hash):
        errs.append("승인의 계획 해시가 64자 16진수가 아니다")
    elif approval.plan_hash != pending.get("plan_hash") or approval.plan_id != pending.get("plan_id"):
        errs.append("승인한 계획(plan_id · 해시)이 대기 파일의 계획과 다르다")
    return errs


class Refused(Exception):
    def __init__(self, check, why):
        super().__init__(why)
        self.check, self.why = check, why


def _refuse(checks, check, why):
    checks.append({"check": check, "ok": False, "why": why})
    raise Refused(check, why)


def _ok(checks, check, **kw):
    checks.append({"check": check, "ok": True, **kw})


def execute_pending(world, pending_path, approval=None, fingerprint_at_plan=None, *, model_id, prompt_version, commit):
    """대기 파일의 계획을 승인 사실(approval)로 실행한다. 반환: {status, executed, checks, steps, record, trace, why}.

    status — refused(검사에서 걸림 · 실행 0 · 기록 없음) / stopped(단계 실패) / unverified(실행함 · 판정 확인 못 함 — 사람 확인)
             / escalated(같은 판정 — 넘김) / changed(판정이 바뀌었으나 PASS 아님 — 사람 확인) / completed(그 부분 PASS)
    """
    pending_path = Path(pending_path)
    red = Redactor(roots=world.roots)
    checks, runs = [], []
    try:
        if consumed_marker(pending_path).exists():
            _refuse(checks, "한 번만", "이미 실행에 쓴 승인 대기다 — 같은 승인으로 두 번 실행하지 않는다")
        _ok(checks, "한 번만")
        try:
            pending = json.loads(pending_path.read_text())
        except (OSError, ValueError) as e:
            _refuse(checks, "대기 파일", f"대기 파일을 읽지 못했다: {type(e).__name__}")
        errs = _approval_errors(approval, pending)
        if errs:
            _refuse(checks, "승인 인자", "; ".join(errs))
        _ok(checks, "승인 인자", by=approval.by, channel=approval.channel)
        steps_saved = pending.get("steps")
        if not isinstance(steps_saved, list) or not steps_saved:
            _refuse(checks, "대기 파일 해시", "대기 파일에 단계가 없다")
        h = plan_hash(steps_saved)
        if h != pending.get("plan_hash") or h[:12] != pending.get("plan_id"):
            _refuse(checks, "대기 파일 해시", "대기 파일의 단계가 저장된 해시와 다르다(변조 또는 손상)")
        _ok(checks, "대기 파일 해시", plan_hash=h)
        action = pending.get("action") or {}
        args = action.get("args") or {}
        try:
            steps = world.steps(action.get("type"), gate=args.get("gate"), role=args.get("role"))
        except WorldError as e:
            _refuse(checks, "명령 틀 재생성", f"명령 틀로 다시 만들지 못했다: {e}")
        if plan_hash(steps) != h:
            _refuse(checks, "명령 틀 재생성", "지금 세계에서 다시 만든 계획이 승인한 계획과 다르다(해시 불일치)")
        _ok(checks, "명령 틀 재생성")
        now_fp = run_fingerprint(world)
        diff = fingerprint_diff(fingerprint_at_plan, now_fp)
        if fingerprint_at_plan is None or diff:
            _refuse(checks, "run 상태 지문", "계획 시점 지문이 없다" if fingerprint_at_plan is None
                    else f"계획 뒤 run 상태가 바뀌었다: {', '.join(diff)}")
        _ok(checks, "run 상태 지문", digest=now_fp["digest"])
        try:
            world.check_executable()
        except WorldError as e:
            _refuse(checks, "실행 가능한 세계", str(e))
        pre = world.precheck()
        if pre is not None and not pre.get("ok"):
            _refuse(checks, "실행용 인터프리터", f"Blender 구간 모듈 점검 실패 — 없음 {pre.get('missing')} (종료 코드 {pre.get('rc')})")
        _ok(checks, "실행 가능한 세계 · 인터프리터")
        try:
            fd = os.open(str(consumed_marker(pending_path)), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            _refuse(checks, "한 번만", "이미 실행에 쓴 승인 대기다(동시 요청) — 실행하지 않았다")
        with os.fdopen(fd, "w") as f:
            json.dump({"plan_hash": h, "approval": approval.as_dict()}, f, ensure_ascii=False)
        _ok(checks, "사용 표지")
    except Refused as r:
        return {"status": "refused", "executed": False, "checks": red.obj(checks)[0], "steps": [], "record": None,
                "trace": None, "why": red.obj(f"{r.check} — {r.why}")[0]}

    before = _before_verdict(world.given)
    g4_before = _g4_count(world)
    stopped = None
    for i, s in enumerate(steps, 1):
        script = Path(s["argv"][1]).name if len(s["argv"]) > 1 else s["argv"][0]
        try:
            rc, out = world.run(s["argv"], s["env"])
        except Exception as e:                       # 시간 초과 등 — 그 자리에서 멈춘다
            rc, out = None, f"{type(e).__name__}: {e}"
        runs.append({"n": i, "script": script, "argv": shlex.join(s["argv"]), "rc": rc, "out_tail": out[-OUT_TAIL:]})
        if rc not in _passing(script):
            stopped = i
            break
    role_changed = [r["n"] for r in runs if r["script"] in ROLE_TOOLS and r["rc"] == 0]
    after = world.after()
    new_g4 = _g4_count(world) > g4_before
    part_after = (after or {}).get("part_verdict")
    if stopped:
        status = "stopped"
        why = f"단계 {stopped}({runs[-1]['script']})에서 멈췄다 — 종료 코드 {runs[-1]['rc']}"
    elif after is None or not new_g4:
        status = "unverified"
        why = ("실행함 · 판정 확인 못 함 — 사람 확인 ("
               + ("이 인계는 G4 부분 판정이 없다" if after is None else "실행 뒤 새 G4 판정이 시도 이력에 없다") + ")")
    elif part_after == before:
        status = "escalated"
        why = f"같은 조치로 같은 판정({before})이 다시 나왔다 — 넘긴다"
    elif part_after == "PASS":
        status = "completed"
        why = f"실행 뒤 그 부분 판정 {before} → PASS"
    else:
        status = "changed"
        why = f"실행 뒤 그 부분 판정 {before} → {part_after} — PASS 가 아니다, 사람 확인"
    note = None
    if role_changed and status != "completed":
        note = (f"역할표는 이미 바뀌었다(단계 {', '.join(map(str, role_changed))} 종료 코드 0) — 되돌리지 않았다. "
                "되돌릴지는 사람이 판단한다(역할표 옆 clip_roles.json.bak_* 가 바꾸기 전 판)")
    rec_path, tr_path = _write(world, pending_path, pending, approval, status, why, note, runs, stopped, role_changed,
                               before, after, checks, fingerprint_at_plan, now_fp, model_id, prompt_version, commit, red)
    return {"status": status, "executed": True, "checks": red.obj(checks)[0], "steps": red.obj(runs)[0],
            "record": rec_path, "trace": tr_path, "why": red.obj(why + (f" · {note}" if note else ""))[0]}


class _Done:
    """record.decision_record 가 읽는 칸만 — 루프의 Agent 대신. approval 은 None 으로 두고 아래에서 HTTP 승인으로 채운다."""
    def __init__(self, decision, rule, outcome, world):
        self.decision, self.rule, self.outcome, self.world, self.approval = decision, rule, outcome, world, None


def _write(world, pending_path, pending, approval, status, why, note, runs, stopped, role_changed, before, after, checks,
           fp_plan, fp_now, model_id, prompt_version, commit, red):
    action = pending["action"]
    summary = pending.get("model_summary") or "(없음)"
    reason = f"{why}{' · ' + note if note else ''} — 모델의 근거(승인 요청 때): {summary}"
    basis = ["agent:http_approval", f"resume:{status}"]
    if status in ("completed",):
        dec = prediction(action["type"], action.get("args"), reason=reason, basis=basis, unsure=False)
    elif status in ("unverified", "changed"):
        dec = prediction(action["type"], action.get("args"), reason=reason, basis=basis, unsure=True)
    else:
        dec = prediction("escalate", {"kind": "other"}, reason=reason, basis=basis, unsure=True)
    rule = world.rules_check()
    rec = RC.decision_record(_Done(dec, rule, after, world), world.given, model_id, prompt_version, commit)
    rec["label"]["approval"] = {"by": "user", "date": approval.at[:10],
                                "text": f"HTTP 승인 — 계획 {approval.plan_id} (해시 {approval.plan_hash[:16]}…) · {approval.at}"}
    pend_rel = f"handoff/{pending_path.name}"
    rec["label"]["evidence"] += [
        {"approval": {"by": approval.by, "at": approval.at, "channel": approval.channel, "plan_hash": approval.plan_hash}},
        {"pending": pend_rel},
        {"execution": {"status": status, "stopped_at": stopped, "role_table_changed_by_steps": role_changed, "note": note,
                       "steps": [{"n": r["n"], "script": r["script"], "rc": r["rc"]} for r in runs],
                       "verdict_before": before, "verdict_after": (after or {}).get("part_verdict")}},
    ]
    out = world.run_dir / "handoff"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"decision_{datetime.now():%Y%m%d_%H%M%S_%f}"
    rec["label"]["evidence"][0]["trace"] = f"handoff/{stem}_trace.json"
    trace = {"kind": "resume", "status": status, "why": why, "note": note, "pending": pend_rel, "action": action,
             "approval": approval.as_dict(), "checks": checks, "fingerprint": {"plan": fp_plan, "now": fp_now},
             "steps": runs, "verdict_before": before, "outcome": after, "rule": rule,
             "exec_python": getattr(world, "exec_python", None)}
    rec, _ = red.obj(rec)
    trace, _ = red.obj(trace)
    (out / f"{stem}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n")
    (out / f"{stem}_trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1) + "\n")
    return out / f"{stem}.json", out / f"{stem}_trace.json"
