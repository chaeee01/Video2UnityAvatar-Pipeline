"""결정 기록 — handoff_decision/2 (set = live) + 옆에 도구 호출 기록(trace). run 폴더의 handoff/ 에 쓴다.

결정 기록은 eval/handoff/schema.json 을 통과해야 한다(시험). 키 · 개인 경로는 가린다(redact).
"""
import json
import subprocess
from datetime import datetime
from pathlib import Path

from .redact import Redactor
from .view_frames import view_frames

POLICY_PATH = "docs/RUNBOOK.md 5.8 · docs/HANDOFF_DECISIONS.md 3 · 5 · 12절"


def repo_commit(repo):
    try:
        return subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def decision_record(agent, given, model_id, prompt_version, commit):
    d = agent.decision
    ap = agent.approval
    rule_id = agent.rule.get("rule")
    given = json.loads(json.dumps(given))
    if given and not given.get("date"):                # 시도 이력에 시각이 없던 run — 오늘로 채우고 표시한다
        today = datetime.now().strftime("%Y-%m-%d")
        given["date"] = given["inputs_checked"] = today
        given["id"] = given["id"].rstrip("-") + "-" + today.replace("-", "")
        given["situation_note"] = "시도 이력에 멈춘 시각(at)이 없어 date 는 기록한 날"
    rec = {
        "schema": "handoff_decision/2",
        "set": "live",
        "given": given,
        "label": {
            "delivered_as": None,
            "action": d["action"],
            "acceptable": None,
            "reason": d["reason"] or None,
            "reason_missing": None if d["reason"] else "에이전트가 사유를 남기지 않았다",
            "decided_by": {"kind": "agent", "model": model_id, "policy": {"path": POLICY_PATH, "commit": commit},
                           "prompt_version": prompt_version},
            "approval": ({"by": "user", "date": ap.at[:10], "text": f"터미널 승인 — 계획 {ap.plan_id} (해시 {ap.plan_hash[:16]}…)"}
                         if ap and ap.by == "terminal" else None),
            "outcome": agent.outcome,
            "rule_solvable": rule_id is not None,
            "rule_id": rule_id,
            "evidence": [{"trace": "handoff/<같은 이름>_trace.json"}],
            "redactions": [],
            "decision_group": {"id": f"live-{given['id']}" if given else "live", "size": 1, "evidence": [],
                               "note": "에이전트 결정 — 단독"},
            "context_after": None,
        },
    }
    if d.get("unsure"):
        rec["label"]["evidence"].append({"unsure": True})
    ep = getattr(agent.world, "exec_python", None)
    if ep:
        rec["label"]["evidence"].append({"exec_python": ep["path"], "source": ep["source"]})
    return rec


def write(agent, run_dir, given, model_id, prompt_version, commit, roots=None):
    out = Path(run_dir) / "handoff"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"decision_{datetime.now():%Y%m%d_%H%M%S_%f}"
    red = Redactor(roots=roots)
    rec = decision_record(agent, given, model_id, prompt_version, commit)
    vf = view_frames(given or {}, getattr(agent.world, "data", None))     # 보는 판단 자리 — 사람이 볼 프레임(모델에게 가지 않는다)
    if vf:
        rec["label"]["evidence"].append({"view_frames": vf})
    rec, _ = red.obj(rec)
    trace, _ = red.obj(agent.trace())
    rec["label"]["evidence"][0]["trace"] = f"handoff/{stem}_trace.json"
    (out / f"{stem}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n")
    (out / f"{stem}_trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1) + "\n")
    return out / f"{stem}.json", out / f"{stem}_trace.json"
