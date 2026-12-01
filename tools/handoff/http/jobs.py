"""작업자 1개 — 에이전트 단계(승인 대기 파일을 쓰는 승인자)와 실행 단계(agent/resume.py). 동시에 도는 인계는 하나뿐이다.

에이전트 단계: 루프(loop.py)를 그대로 돌린다. 승인자는 PendingApprover 에 "계획 시점 run 상태 지문"만 더한 것 — 승인 요청이 온
  그 순간의 지문을 상태 파일에 적는다. 루프가 승인 대기로 끝나면 awaiting_approval + 새 승인 코드(표준 출력에만).
실행 단계: HTTP 층이 승인 코드 · 계획 해시 · 지문을 확인한 뒤에만 GrantedApproval 을 만들어 resume.execute_pending 에 넘긴다.
  resume 의 결과 상태를 그대로 HTTP 상태로 싣는다. refused 는 실행 0 — 승인 대기를 소모하지 않는다(새 코드로 다시 승인 대기).
  다만 지문 불일치는 stale(다시 승인해도 통과할 수 없다), "한 번만" 거부는 error 로 끝낸다.
"""
import json
import traceback
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import timedelta

from ..agent import approval as AP, loop as L, record as RC, resume as RS
from ..agent.prompt import system_prompt
from ..agent.world import LiveWorld
from .store import _iso

RESUME_STATES = ("completed", "changed", "escalated", "unverified", "stopped")


class PlanTimeApprover(AP.PendingApprover):
    """비대화형 승인자 — 대기 파일을 쓰고, 그 순간의 run 상태 지문을 남긴다(approval.py 는 바꾸지 않는다)."""

    def __init__(self, path, world, now_fn):
        super().__init__(path)
        self.world, self.now = world, now_fn
        self.fingerprint = self.at = None

    def ask(self, plan, model_summary):
        res = super().ask(plan, model_summary)
        self.fingerprint, self.at = RS.run_fingerprint(self.world), self.now()
        return res


class Jobs:
    def __init__(self, cfg, store, red, announce, log):
        self.cfg, self.store, self.red, self.announce, self.log = cfg, store, red, announce, log
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="handoff")
        self.futures = []

    def submit(self, fn, *args):
        self.futures.append(self.pool.submit(self._guard, fn, *args))

    def drain(self, timeout=None):
        """시험 · 종료용 — 제출한 작업이 끝날 때까지 기다린다."""
        wait(self.futures, timeout=timeout)

    def shutdown(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _guard(self, fn, st, *args):
        try:
            fn(st, *args)
        except Exception as e:                                   # 상태에 남기고 서버는 계속 — 키 · 토큰은 가린다
            self.log(f"인계 {st['id']} 오류 — {type(e).__name__}")
            self.store.move(st, "error", self.red.obj(f"{type(e).__name__}: {e}")[0],
                            error=self.red.obj(traceback.format_exc()[-1500:])[0])

    def world(self, st):
        c = self.cfg
        return LiveWorld(self.store.data / "runs" / st["run"], self.store.data, c.repo, character=st.get("character"),
                         handoff=st.get("handoff"), runner=c.runner, real_data=c.real_data, exec_python=c.exec_python)

    def rel(self, p, run_dir):
        return str(p.relative_to(run_dir))

    # ------------------------------------------------------------ 에이전트 단계
    def agent(self, st):
        self.store.move(st, "running")
        w = self.world(st)
        if w.given is None:
            self.store.move(st, "error", f"인계 자리에서 멈춘 run 이 아니다 (인계: {w.handoffs})")
            return
        model = self.cfg.model_factory()
        sysp, ver = system_prompt(self.cfg.prompt_version)
        pend = w.run_dir / "handoff" / f"pending_{self.store.now():%Y%m%d_%H%M%S_%f}.json"
        approver = PlanTimeApprover(pend, w, self.store.now)
        agent = L.Agent(model, w, approver, sysp, limits=self.cfg.limits)
        g = w.given
        agent.run(f"인계: run {w.run_dir.name}, 클립 {w.name}, 캐릭터 {w.character}, 인계 종류 {g['handoff']}. "
                  f"도구로 조회하고 기준 문서대로 결정하라.")
        model_id = getattr(model, "name", self.cfg.model_name)
        dec, tr = RC.write(agent, w.run_dir, g, model_id, ver, self.cfg.commit, roots=w.roots)
        fields = {"model_id": model_id, "prompt_version": ver,
                  "records": st["records"] + [self.rel(dec, w.run_dir), self.rel(tr, w.run_dir)],
                  "decision": agent.decision, "usage": agent.usage, "tool_calls": self.red.obj(agent.log)[0]}
        if agent.pending is None or approver.fingerprint is None:
            self.store.move(st, "decided", "에이전트가 결정했다(실행 없음 또는 루프 안에서 끝남)", **fields)
            return
        with self.store.lock:
            pend_at = approver.at
            plan = json.loads(pend.read_text())
            self.store.move(st, "awaiting_approval", "승인 대기 — 사람의 HTTP 승인을 기다린다", **fields,
                            pending=self.rel(pend, w.run_dir), plan_id=plan["plan_id"], plan_hash=plan["plan_hash"],
                            fingerprint_at_plan=approver.fingerprint, pending_at=_iso(pend_at),
                            expires_at=_iso(pend_at + timedelta(hours=self.cfg.expire_hours)))
            code = self.store.issue_code(st)
        self.announce(st, code, "승인 요청")

    # ------------------------------------------------------------ 실행 단계
    def execute(self, st, approval):
        w = self.world(st)
        res = RS.execute_pending(w, w.run_dir / st["pending"], approval, st["fingerprint_at_plan"],
                                 model_id=st.get("model_id") or self.cfg.model_name,
                                 prompt_version=st.get("prompt_version") or self.cfg.prompt_version, commit=self.cfg.commit)
        if res["status"] == "refused":
            failed = next((c["check"] for c in reversed(res["checks"]) if not c["ok"]), None)
            if failed == "run 상태 지문":
                self.store.move(st, "stale", res["why"], last_refusal=res["why"])
            elif failed == "한 번만":
                self.store.move(st, "error", res["why"], last_refusal=res["why"])
            else:                                                # 실행 0 — 승인 대기를 소모하지 않는다
                with self.store.lock:
                    self.store.move(st, "awaiting_approval", f"실행 전 검사에서 거부 — 실행 0, 다시 승인 대기: {res['why']}",
                                    last_refusal=res["why"])
                    code = self.store.issue_code(st)
                self.announce(st, code, f"실행 전 검사에서 거부됐다 — {res['why']}")
            return
        execution = {"status": res["status"], "why": res["why"],
                     "steps": [{"n": s["n"], "script": s["script"], "rc": s["rc"]} for s in res["steps"]]}
        self.store.move(st, res["status"], res["why"], execution=execution,
                        records=st["records"] + [self.rel(res["record"], w.run_dir), self.rel(res["trace"], w.run_dir)])
