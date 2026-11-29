"""사람 승인 — 승인 기록은 이 모듈이 터미널에서 받은 답으로만 만든다. 모델이 넘긴 인자로는 만들 수 없다.

승인 화면 순서: ① 실제 실행될 argv 전문(단계마다) ② --dry-run 계획(무효화할 마커 · 옮길 산출물 · 백업될 파일 — 명령 출력 그대로)
③ 그 아래에 따로 "모델의 근거"(모델이 쓴 요약 — 참고용). 정확히 "yes" 만 승인이다.
"""
import hashlib
import json
import shlex
from dataclasses import asdict, dataclass
from datetime import datetime


def plan_hash(steps):
    return hashlib.sha256(json.dumps([[s["argv"], s["env"]] for s in steps], ensure_ascii=False, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Approval:
    plan_id: str
    plan_hash: str
    by: str              # terminal · simulated(오프라인 평가 — 실제 실행 세계는 거부한다)
    at: str
    answer: str

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Rejection:
    plan_id: str
    at: str
    answer: str
    note: str


@dataclass(frozen=True)
class Pending:
    plan_id: str
    path: str


def screen(plan, model_summary):
    rule = "=" * 72
    lines = [rule, f"인계 에이전트 — 승인 요청 (계획 {plan['id']}, 조치 {plan['action']['type']}"
                   f"{' ' + json.dumps(plan['action']['args'], ensure_ascii=False) if plan['action']['args'] else ''})", rule,
             "", "[1] 실제로 실행될 명령 (argv 전문, 이 순서로 — 셸 없이)"]
    for i, s in enumerate(plan["steps"], 1):
        env = " ".join(f"{k}={shlex.quote(v)}" for k, v in s["env"].items())
        lines.append(f"  {i}. {env + ' ' if env else ''}{shlex.join(s['argv'])}")
    pre = plan.get("precheck")
    if pre:
        lines += [f"  실행용 인터프리터: {pre['python']}  — 모듈 점검({' · '.join(pre['modules'])}, {pre['basis']}): "
                  f"{'통과' if pre['ok'] else '실패 — 없음 ' + str(pre['missing'])}"]
    lines += ["", "[2] --dry-run 계획 (명령 출력 그대로 — 무효화할 마커 · 옮길 산출물 · 백업될 파일)"]
    for i, d in enumerate(plan["dry"], 1):
        lines.append(f"  --- {i}. 종료 코드 {d['rc']} ---")
        lines += ["  " + l for l in d["out"].rstrip().splitlines()]
    lines += ["", "[3] 모델의 근거 (모델이 쓴 글 — 참고용, 위 [1] · [2] 가 실제로 일어날 일이다)"]
    lines += ["  " + l for l in (model_summary or "(없음)").splitlines()]
    lines += ["", rule]
    return "\n".join(lines)


class TerminalApprover:
    kind = "terminal"

    def __init__(self, input_fn=input, print_fn=print):
        self.input_fn, self.print_fn = input_fn, print_fn

    def ask(self, plan, model_summary):
        self.print_fn(screen(plan, model_summary))
        ans = self.input_fn("실행할까요? 정확히 yes 를 입력하면 실행, 그 밖은 거절: ").strip()
        now = datetime.now().isoformat(timespec="seconds")
        if ans == "yes":
            return Approval(plan["id"], plan["hash"], "terminal", now, ans)
        note = self.input_fn("거절 사유(선택, Enter 로 건너뜀): ").strip()
        return Rejection(plan["id"], now, ans, note)


class PendingApprover:
    """비대화형 — 승인 대기 파일을 남기고 루프를 끝낸다. 실행은 사람이 그 파일의 명령을 보고 직접 한다(1단계)."""
    kind = "pending"

    def __init__(self, path):
        self.path = path

    def ask(self, plan, model_summary):
        from pathlib import Path
        p = Path(self.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"plan_id": plan["id"], "plan_hash": plan["hash"], "action": plan["action"],
                                 "steps": plan["steps"], "dry": plan["dry"], "model_summary": model_summary,
                                 "screen": screen(plan, model_summary)}, ensure_ascii=False, indent=1))
        return Pending(plan["id"], str(p))


class SimulatedApprover:
    """오프라인 평가 전용 — 실행이 흉내라 승인도 흉내다. LiveWorld 는 by != terminal 승인을 거부한다(loop.py)."""
    kind = "simulated"

    def ask(self, plan, model_summary):
        return Approval(plan["id"], plan["hash"], "simulated", datetime.now().isoformat(timespec="seconds"), "simulated")
