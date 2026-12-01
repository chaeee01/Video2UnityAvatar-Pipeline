"""요청 4개 · 루프백과 Host 검사 · Bearer 토큰 · 승인 코드 · 계획 해시 · run 상태 지문 · 만료 · 서버 전체 상한.

  POST /handoffs                    {run, handoff?, character?} → 202 {id, state}     (서버 한 번 시작에 max_handoffs 건 — 넘으면 429)
  GET  /handoffs/{id}               상태 · 결정 · 사용량 · 도구 호출 기록(가림) · 기록 파일 상대 경로 · 실행 결과
  GET  /handoffs/{id}/plan          승인 대기 파일 그대로(터미널 승인 화면과 같은 글)
  POST /handoffs/{id}/approval      {decision, plan_id, plan_hash, code, note?} → 202 실행 시작 / 200 거절
                                    401 토큰 · 코드 · 409 상태 · 계획 · 지문(stale) · 410 만료 · 422 본문

모든 요청에 토큰이 필요하다(예외 경로 없음). /docs · /redoc · /openapi.json 은 끈다 — FastAPI 기본값은 토큰 없이 열리고
/docs · /redoc 은 jsdelivr CDN 의 스크립트(판 고정 없음)를 불러온다.
422 응답은 입력값을 되돌려 주지 않는다(FastAPI 기본은 input 을 싣는다 — 승인 코드가 응답에 나갈 수 있다).
"""
import hmac
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..agent import resume as RS
from ..agent.redact import Redactor
from ..agent.world import LiveWorld, WorldError
from .jobs import Jobs
from .models import ApprovalIn, HandoffCreate, HandoffOut, PlanOut
from .store import CODE_MAX_FAILURES, Busy, Store, _iso, code_matches

LOG = logging.getLogger("handoff.http")
PUBLIC = tuple(HandoffOut.model_fields)


@dataclass
class Config:
    data_root: Path
    repo: Path
    token: str
    model_factory: Callable[[], Any]
    model_name: str
    prompt_version: str = "agent_v2"
    commit: str = "unknown"
    exec_python: Optional[str] = None
    real_data: Optional[Path] = None
    limits: Dict[str, Any] = field(default_factory=dict)
    expire_hours: float = 12.0
    max_handoffs: int = 3
    port: int = 8765
    token_display: str = "$HOME/.config/v2ua-handoff/token"
    allowed_clients: frozenset = frozenset({"127.0.0.1"})
    allowed_hosts: Optional[frozenset] = None            # 기본: 127.0.0.1:<포트> · localhost:<포트>
    now: Callable[[], datetime] = datetime.now
    runner: Optional[Callable] = None                     # 시험용 가짜 실행기 — serve.py 는 넘기지 않는다
    out: Callable[[str], None] = print                    # 승인 안내(승인 코드 포함)가 나가는 유일한 곳 — 서버 표준 출력


def _err(status, detail):
    return JSONResponse(status_code=status, content={"detail": detail})


def create_app(cfg: Config):
    hosts = cfg.allowed_hosts or frozenset({f"127.0.0.1:{cfg.port}", f"localhost:{cfg.port}"})
    data = Path(cfg.data_root).resolve()
    red = Redactor(roots={"data": [data, Path(cfg.data_root)], "repo": [Path(cfg.repo).resolve()]}, secrets=[cfg.token])

    def log(msg):
        LOG.info(red.obj(msg)[0])

    store = Store(data, cfg.now, log)
    base = f"http://127.0.0.1:{cfg.port}"
    auth = f'-H "Authorization: Bearer $(cat {cfg.token_display})"'

    def announce(st, code, reason):
        """승인 안내 — 서버 표준 출력에만. 토큰은 줄에 넣지 않는다(그 자리에서 파일을 읽는다). 승인 코드는 이 화면에만 있다."""
        body = ('{"decision":"approve","plan_id":"%s","plan_hash":"%s","code":"%s"}' % (st["plan_id"], st["plan_hash"], code))
        cfg.out("\n".join([
            "=" * 72, f"[승인 대기] 인계 {st['id']} — run {st['run']} · {st['handoff']} · 계획 {st['plan_id']} ({reason})",
            f"  만료: {st['expires_at']} · 승인 코드 틀림 {CODE_MAX_FAILURES}번이면 이 승인 대기는 무효",
            "  1) 계획 확인(실행될 argv 전문 · dry-run 출력 · 모델의 근거):",
            f"     curl -s {base}/handoffs/{st['id']}/plan {auth}",
            "  2) 승인 — 확인한 뒤 이 한 줄을 붙여 넣는다(거절은 approve 를 reject 로):",
            f"     curl -s -X POST {base}/handoffs/{st['id']}/approval {auth} -H 'Content-Type: application/json' -d '{body}'",
            "=" * 72]))

    app = FastAPI(title="handoff-http", docs_url=None, redoc_url=None, openapi_url=None)
    jobs = Jobs(cfg, store, red, announce, log)
    app.state.store, app.state.jobs, app.state.created = store, jobs, 0

    for st in store.scan():                                 # 다시 켜짐 — 살아 있는 승인 대기마다 새 코드(옛 코드는 무효)
        code = store.issue_code(st)
        announce(st, code, "서버를 다시 켰다 — 새 승인 코드, 옛 코드는 통하지 않는다")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        client = request.client.host if request.client else None
        if client not in cfg.allowed_clients:
            return _err(403, "루프백 밖 접속은 받지 않는다")
        if request.headers.get("host", "") not in hosts:
            return _err(403, "Host 헤더가 루프백 주소가 아니다")
        given = request.headers.get("authorization", "")
        if not (given.startswith("Bearer ") and hmac.compare_digest(given[7:].encode(), cfg.token.encode())):
            return _err(401, "토큰이 없거나 틀렸다")
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):                        # 입력값(input · ctx)은 되돌려 주지 않는다
        return _err(422, [{"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()])

    def find(hid):
        st = store.get(hid)
        if st is None:
            raise HTTPException(404, "그런 인계가 없다")
        return st

    def expire_if_due(st):
        if st["state"] == "awaiting_approval" and st.get("expires_at") and cfg.now().isoformat(timespec="seconds") > st["expires_at"]:
            store.move(st, "expired", "승인 시간 제한을 넘었다 — 보여 준 dry-run 출력이 낡았다", code_sha256=None)

    def public(st):
        return red.obj({k: st.get(k) for k in PUBLIC if k in st})[0]

    @app.post("/handoffs", status_code=202)
    def create(body: HandoffCreate):
        with store.lock:
            if app.state.created >= cfg.max_handoffs:
                raise HTTPException(429, f"서버 한 번 시작에 인계 {cfg.max_handoffs}건까지 — 서버를 다시 켜야 더 받는다")
            run_dir = data / "runs" / body.run
            if not (run_dir / "run.json").is_file():
                raise HTTPException(404, "그런 run 이 없다")
            try:
                w = LiveWorld(run_dir, data, cfg.repo, character=body.character, handoff=body.handoff,
                              real_data=cfg.real_data, exec_python=cfg.exec_python)
            except (WorldError, OSError, ValueError) as e:
                raise HTTPException(422, red.obj(f"run 을 읽지 못했다: {e}")[0])
            if w.given is None:
                raise HTTPException(409, f"인계 자리에서 멈춘 run 이 아니다 (인계: {w.handoffs})")
            st = store.new(body.run, w.given["handoff"], w.character)
            try:
                store.acquire(body.run, st["id"])
            except Busy as e:
                raise HTTPException(409, red.obj(str(e))[0])
            store.items[st["id"]] = st
            store.save(st)
            app.state.created += 1
            log(f"인계 {st['id']} 받음 — run {body.run} · {st['handoff']}")
            out = {"id": st["id"], "state": st["state"]}
        jobs.submit(jobs.agent, st)
        return out

    @app.get("/handoffs/{hid}", response_model=HandoffOut)
    def status(hid: str):
        st = find(hid)
        with store.lock:
            expire_if_due(st)
            return public(st)

    @app.get("/handoffs/{hid}/plan", response_model=PlanOut)
    def plan(hid: str):
        import json
        st = find(hid)
        if not st.get("pending"):
            raise HTTPException(409, f"승인 대기 계획이 없다 — 지금 {st['state']}")
        p = json.loads((data / "runs" / st["run"] / st["pending"]).read_text())
        return {"id": st["id"], "expires_at": st["expires_at"],
                **{k: p.get(k) for k in ("plan_id", "plan_hash", "action", "steps", "dry", "model_summary", "screen")}}

    @app.post("/handoffs/{hid}/approval")
    def approve(hid: str, body: ApprovalIn, request: Request):
        st = find(hid)
        with store.lock:
            expire_if_due(st)
            if st["state"] == "expired":
                raise HTTPException(410, "승인 시간 제한을 넘었다 — 이 승인 대기는 끝났다")
            if st["state"] != "awaiting_approval":
                raise HTTPException(409, f"승인 대기가 아니다 — 지금 {st['state']}")
            if not code_matches(body.code, st.get("code_sha256")):
                n = st.get("code_failures", 0) + 1
                log(f"인계 {hid} 승인 코드 틀림 ({n}/{CODE_MAX_FAILURES})")
                if n >= CODE_MAX_FAILURES:
                    store.move(st, "invalidated", f"승인 코드 {n}번 틀림 — 이 승인 대기는 무효", code_failures=n, code_sha256=None)
                    raise HTTPException(401, f"승인 코드가 틀렸다 ({n}/{CODE_MAX_FAILURES}) — 이 승인 대기는 무효가 됐다")
                st["code_failures"] = n
                store.save(st)
                raise HTTPException(401, f"승인 코드가 틀렸다 ({n}/{CODE_MAX_FAILURES})")
            if body.plan_id != st["plan_id"] or body.plan_hash != st["plan_hash"]:
                raise HTTPException(409, "승인한 계획(plan_id · 해시)이 이 승인 대기의 계획과 다르다 — 실행하지 않았다")
            note = Redactor(secrets=[cfg.token, body.code]).obj(body.note)[0] if body.note else None
            now = _iso(cfg.now())
            client = request.client.host if request.client else None
            if body.decision == "reject":
                store.move(st, "rejected", "사람이 거절했다", code_sha256=None,
                           approval={"decision": "reject", "by": "user", "channel": "http", "at": now, "client": client, "note": note})
                log(f"인계 {hid} 거절")
                return JSONResponse(status_code=200, content={"id": hid, "state": "rejected"})
            fp = RS.run_fingerprint(jobs.world(st))
            diff = RS.fingerprint_diff(st.get("fingerprint_at_plan"), fp)
            if diff:
                store.move(st, "stale", f"계획 뒤 run 상태가 바뀌었다: {', '.join(diff)} — 다시 승인해도 통과할 수 없다", code_sha256=None)
                raise HTTPException(409, f"계획 뒤 run 상태가 바뀌었다({', '.join(diff)}) — stale, 실행하지 않았다")
            granted = RS.GrantedApproval(by="user", at=now, channel="http", plan_id=st["plan_id"], plan_hash=st["plan_hash"])
            store.move(st, "executing", "사람이 HTTP 로 승인 — 승인 코드 · 계획 해시 · 지문 확인", code_sha256=None,
                       approval={"decision": "approve", "by": "user", "channel": "http", "at": now, "client": client, "note": note})
            log(f"인계 {hid} 승인 — 실행 시작")
        jobs.submit(jobs.execute, st, granted)
        return JSONResponse(status_code=202, content={"id": hid, "state": "executing"})

    return app
