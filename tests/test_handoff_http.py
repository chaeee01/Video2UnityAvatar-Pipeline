#!/usr/bin/env python3
"""인계 HTTP 승인 창구(tools/handoff/http/) — 2단계. TestClient · 가짜 모델 · 가짜 실행기. LLM · 네트워크 호출 0, 포트를 열지 않는다.

  ~/.venvs/handoff-http/bin/python tests/test_handoff_http.py

FastAPI 가 없는 인터프리터에서는 건너뛰고 0 으로 끝난다(CI 의존성은 3단계에서 더한다).
가짜 볼륨 · 가짜 실행기는 test_handoff_agent 와 같은 것(G4 바닥 CHECK → rebake_ground_align → G4 PASS).
"""
import hashlib
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
except ImportError:
    print("건너뜀 — fastapi 없음 (~/.venvs/handoff-http 에서 돌린다 · CI 는 3단계)")
    sys.exit(0)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))
from handoff.agent import resume as RS                                                      # noqa: E402
from handoff.agent.model_fake import ScriptedModel                                          # noqa: E402
from handoff.http import serve as SV                                                        # noqa: E402
from handoff.http.app import Config, create_app                                             # noqa: E402
from handoff.http.store import CODE_MAX_FAILURES                                            # noqa: E402
from test_handoff_agent import CH, FAKE_KEY, KEY, NORMAL, fake_runner, make_vol, schema_errors   # noqa: E402

OK = True
TOKEN = "tok-" + "Z" * 40
CODE_RE = re.compile(r'"code":"([^"]+)"')
SEEN = []                      # 모든 응답 본문 — 끝에서 토큰 · 승인 코드 전수 검사
LOGS = []


class _Cap(logging.Handler):
    def emit(self, r):
        LOGS.append(self.format(r))


logging.getLogger("handoff.http").addHandler(_Cap())
logging.getLogger("handoff.http").setLevel(logging.INFO)


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:400] if got != '' else ''}")


class Clock:
    """주입 시계 — 부를 때마다 1초씩 간다(대기 파일 이름이 겹치지 않게). skip 으로 건너뛴다."""
    def __init__(self):
        self.t = datetime(2026, 12, 1, 12, 0, 0)

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t

    def skip(self, **kw):
        self.t += timedelta(**kw)


class Env:
    def __init__(self, tmp, runs=1, after="PASS", runner=None, **over):
        self.tmp = Path(tmp)
        self.vol, self.run = make_vol(tmp, extra_log=FAKE_KEY)
        self.runs = [self.run]
        for i in range(1, runs):                                  # 같은 클립의 run 사본 — 겹침 · 상한 시험용
            r = self.run.with_name(self.run.name[:-1] + str(i))
            shutil.copytree(self.run, r)
            self.runs.append(r)
        self.calls, self.out, self.clock = [], [], Clock()
        self.after, self.runner, self.over = after, runner, over
        self.app = self.new_app()

    def cfg(self):
        c = dict(data_root=self.vol / "data", repo=REPO, token=TOKEN, model_factory=lambda: ScriptedModel(NORMAL[:5]),
                 model_name="fake-scripted", commit="test", real_data=self.tmp / "진짜_data",
                 runner=self.runner or fake_runner(self.run, self.calls, self.after), exec_python=EXEC_PY, allowed_clients=frozenset({"testclient"}),
                 allowed_hosts=frozenset({"testserver"}), out=self.out.append, now=self.clock)
        c.update(self.over)
        return Config(**c)

    def new_app(self):
        self.app = create_app(self.cfg())
        self.client = TestClient(self.app, headers={"Authorization": f"Bearer {TOKEN}"})
        return self.app

    def req(self, method, url, client=None, **kw):
        r = (client or self.client).request(method, url, **kw)
        SEEN.append(r.text)
        return r

    def create(self, run=None, **body):
        r = self.req("POST", "/handoffs", json={"run": (run or self.run).name, **body})
        self.app.state.jobs.drain()
        return r

    def state(self, hid):
        return self.req("GET", f"/handoffs/{hid}").json()

    def code(self):
        return CODE_RE.findall(self.out[-1])[-1]

    def approve(self, hid, decision="approve", client=None, **over):
        st = self.state(hid)
        body = {"decision": decision, "plan_id": st["plan_id"], "plan_hash": st["plan_hash"], "code": self.code(), **over}
        r = self.req("POST", f"/handoffs/{hid}/approval", client=client, json=body)
        self.app.state.jobs.drain()
        return r

    def real(self):
        return [c for c in self.calls if "--dry-run" not in c]

    def awaiting(self, run=None):
        r = self.create(run)
        assert r.status_code == 202, r.text
        hid = r.json()["id"]
        assert self.state(hid)["state"] == "awaiting_approval", self.state(hid)
        return hid


def exec_python():
    """실행 단계 인터프리터 — Blender 구간 모듈(numpy · joblib)이 있는 것(실제 사용과 같다: 에이전트 venv 에는 numpy 가 없다)."""
    import subprocess
    for c in (sys.executable, "/usr/bin/python3", shutil.which("python3")):
        if c and subprocess.run([c, "-c", "import numpy, joblib"], capture_output=True).returncode == 0:
            return str(Path(c))
    print("건너뜀 — numpy · joblib 있는 인터프리터 없음")
    sys.exit(0)


EXEC_PY = None


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    global EXEC_PY
    EXEC_PY = exec_python()
    os.environ["GEMINI_API_KEY"] = FAKE_KEY
    os.environ.pop("GOOGLE_API_KEY", None)
    all_codes, files = [], []

    def collect(e):
        all_codes.extend(c for o in e.out for c in CODE_RE.findall(o))
        files.extend(p.read_text(errors="replace") for r in e.runs for p in (r / "handoff").rglob("*") if p.is_file())
        files.extend(p.read_text(errors="replace") for p in (e.vol / "data" / "06_rig").rglob("*.json"))

    print("1. 정상 — 생성 → 승인 대기 → /plan → 승인(코드 · 해시) → 실행 → completed")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        r = e.create()
        hid = r.json()["id"]
        check("POST /handoffs 202 · queued", r.status_code == 202 and r.json()["state"] == "queued", r.text)
        st = e.state(hid)
        check("에이전트 단계 → awaiting_approval · 계획 해시 64자 · 만료 = 대기 + 12시간", st["state"] == "awaiting_approval"
              and len(st["plan_hash"]) == 64 and st["expires_at"] > st["created_at"], st)
        p = e.req("GET", f"/handoffs/{hid}/plan").json()
        check("/plan = 대기 파일(화면 · argv 2단계 · dry-run)", p["plan_hash"] == st["plan_hash"] and "승인 요청" in p["screen"]
              and len(p["steps"]) == 2 and p["dry"], list(p))
        ann = e.out[-1]
        check("안내: 계획 확인 curl · 승인 curl 한 줄 · 토큰은 $(cat 파일) · 토큰 값 없음",
              f"/handoffs/{hid}/plan" in ann and "/approval" in ann and "$(cat $HOME/.config/v2ua-handoff/token)" in ann
              and TOKEN not in ann and len(CODE_RE.findall(ann)) == 1, ann)
        sf = json.loads((e.run / "handoff" / f"http_{hid}.json").read_text())
        check("상태 파일: 코드는 sha256 만 · 계획 시점 지문 · 0600", sf["code_sha256"] == hashlib.sha256(e.code().encode()).hexdigest()
              and e.code() not in json.dumps(sf) and sf["fingerprint_at_plan"]["digest"]
              and (os.stat(e.run / "handoff" / f"http_{hid}.json").st_mode & 0o777) == 0o600)
        pend_rec = e.run / st["records"][0]
        before = sha(pend_rec)
        r = e.approve(hid)
        st = e.state(hid)
        check("승인 202 → completed · 실제 실행 2단계", r.status_code == 202 and st["state"] == "completed" and len(e.real()) == 2,
              (r.text, st["state"], st.get("execution")))
        rec = json.loads((e.run / st["records"][-2]).read_text())
        check("새 결정 기록 schema 통과 · 승인 칸 HTTP · evidence 창구 http · 대기 때 기록 그대로",
              not schema_errors(rec) and rec["label"]["approval"]["text"].startswith("HTTP 승인")
              and any(x.get("approval", {}).get("channel") == "http" for x in rec["label"]["evidence"]) and sha(pend_rec) == before,
              schema_errors(rec))
        check("상태에 승인(by user · 창구 http · client) · 코드 sha 지움", st["approval"]["channel"] == "http"
              and st["approval"]["by"] == "user" and json.loads((e.run / "handoff" / f"http_{hid}.json").read_text())["code_sha256"] is None)
        check("run 잠금 풀림", not (e.run / "handoff" / ".http_lock").exists())
        collect(e)

    print("2. 거절 · 실행 결과 상태(stopped · escalated)")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        r = e.approve(hid, "reject", note="dry-run 을 더 보고 싶다")
        check("reject → 200 rejected · 실행 0 · 대기 파일 미사용", r.status_code == 200 and e.state(hid)["state"] == "rejected"
              and not e.real() and not list((e.run / "handoff").glob("*.consumed")), r.text)
        r = e.approve(hid)
        check("거절 뒤 승인 → 409", r.status_code == 409, r.text)
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp, after="CHECK")
        hid = e.awaiting()
        e.approve(hid)
        check("같은 판정 → escalated", e.state(hid)["state"] == "escalated", e.state(hid).get("execution"))
    with tempfile.TemporaryDirectory() as tmp:
        calls = []
        e = Env(tmp)
        base = fake_runner(e.run, e.calls)
        e.runner = lambda argv, env: (1, "가짜 실패\n") if "orchestrate.py" in argv[1] and "--dry-run" not in argv \
            else base(argv, env)
        e.new_app()
        hid = e.awaiting()
        e.approve(hid)
        st = e.state(hid)
        check("둘째 단계 실패 → stopped · 종료 코드 [0, 1] · '역할표는 이미 바뀌었다'", st["state"] == "stopped"
              and [s["rc"] for s in st["execution"]["steps"]] == [0, 1] and "역할표는 이미 바뀌었다" in st["execution"]["why"],
              st.get("execution"))
        del calls

    print("3. 토큰 · 루프백 · Host · /docs")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        bare = TestClient(e.app)
        for m, u in (("POST", "/handoffs"), ("GET", f"/handoffs/{hid}"), ("GET", f"/handoffs/{hid}/plan"),
                     ("POST", f"/handoffs/{hid}/approval")):
            r0 = e.req(m, u, client=bare, json={})
            r1 = e.req(m, u, client=bare, json={}, headers={"Authorization": "Bearer " + "x" * 43})
            check(f"{m} {u.replace(hid, '<id>')} — 토큰 없음 401 · 틀림 401", r0.status_code == 401 and r1.status_code == 401)
        for u in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            r0, r1 = e.req("GET", u, client=bare), e.req("GET", u)
            check(f"{u} — 토큰 없음 401 · 토큰 있어도 404(끔) · CDN 0", r0.status_code == 401 and r1.status_code == 404
                  and "cdn" not in r0.text + r1.text)
        r = e.req("GET", f"/handoffs/{hid}", headers={"Host": "evil.example:8765"})
        check("바깥 Host 헤더 → 403", r.status_code == 403, r.text)
        e.over = {"allowed_hosts": None}
        e.new_app()
        r = e.req("GET", f"/handoffs/{hid}")
        check("기본 Host 목록(127.0.0.1:포트 · localhost:포트)에 testserver 없음 → 403", r.status_code == 403)
        e.over = {"allowed_clients": frozenset({"127.0.0.1"})}
        e.new_app()
        r = e.req("GET", f"/handoffs/{hid}")
        check("루프백이 아닌 client(testclient) → 403 — 기본 허용은 127.0.0.1 만", r.status_code == 403, r.text)
        check("FastAPI 문서 경로 설정 None", e.app.docs_url is None and e.app.redoc_url is None and e.app.openapi_url is None)

    print("4. 계획 해시 · plan_id 불일치")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        h = e.state(hid)["plan_hash"]
        r = e.approve(hid, plan_hash=("0" if h[0] != "0" else "1") + h[1:])
        check("해시 한 글자 → 409 · 실행 0 · 승인 대기 유지", r.status_code == 409 and not e.real()
              and e.state(hid)["state"] == "awaiting_approval", r.text)
        r = e.approve(hid, plan_id="0" * 12)
        check("plan_id 다름 → 409 · 실행 0", r.status_code == 409 and not e.real(), r.text)
        r = e.approve(hid)
        check("같은 코드로 맞는 해시 → 202(해시 불일치는 코드를 소모하지 않는다)", r.status_code == 202, r.text)

    print("5. 한 번만 — 차례로 2번 · 동시 2개")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        st = e.state(hid)
        code = e.code()
        body = {"decision": "approve", "plan_id": st["plan_id"], "plan_hash": st["plan_hash"], "code": code}
        r1 = e.approve(hid)
        r2 = e.req("POST", f"/handoffs/{hid}/approval", json=body)
        check("차례로 → 202 · 409 · 실제 실행 2단계(1번)", (r1.status_code, r2.status_code) == (202, 409) and len(e.real()) == 2,
              r2.text)
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        st = e.state(hid)
        body = {"decision": "approve", "plan_id": st["plan_id"], "plan_hash": st["plan_hash"], "code": e.code()}
        res, cl = [], [TestClient(e.app, headers={"Authorization": f"Bearer {TOKEN}"}) for _ in range(2)]
        ts = [threading.Thread(target=lambda c=c: res.append(e.req("POST", f"/handoffs/{hid}/approval", client=c, json=body)))
              for c in cl]
        [t.start() for t in ts]
        [t.join() for t in ts]
        e.app.state.jobs.drain()
        check("동시 2개 → 202 하나 · 409 하나 · 실제 실행 1번", sorted(r.status_code for r in res) == [202, 409]
              and len(e.real()) == 2, [r.status_code for r in res])

    print("6. 바인딩 · 토큰 파일 (serve.main — 포트를 열지 않는 가짜 서버)")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        tok = Path(tmp) / "cfg" / "token"
        seen = {}

        def fake_server(app, host, port):
            seen.update(host=host, port=port, mode=oct(tok.stat().st_mode & 0o777),
                        dir_mode=oct(tok.parent.stat().st_mode & 0o777), token=tok.read_text())
        args = ["--data-root", str(e.vol / "data"), "--model", "fake", "--real-data", str(Path(tmp) / "진짜_data")]
        outs = []
        for h in ("0.0.0.0", "::", "::1", "localhost", "192.168.0.10"):
            rc = SV.main(args + ["--host", h], token_path=tok, run_server=fake_server, out=outs.append,
                         model_factory=lambda: ScriptedModel([]))
            check(f"--host {h} → 종료 코드 1 · 토큰 파일 안 만듦 · 서버 안 띄움", rc == 1 and not tok.exists() and not seen)
        rc = SV.main(args[:4] + ["--real-data", str(e.vol / "data")], token_path=tok, run_server=fake_server, out=outs.append,
                     model_factory=lambda: ScriptedModel([]))
        check("실제 데이터 자리를 데이터 뿌리로 → 1", rc == 1 and not seen)
        rc = SV.main(args, token_path=tok, run_server=fake_server, out=outs.append, model_factory=lambda: ScriptedModel([]))
        check("정상 시작 → 127.0.0.1 · 실행 중 토큰 파일 0600 · 폴더 0700 · 종료 뒤 지움", rc == 0 and seen["host"] == "127.0.0.1"
              and seen["mode"] == "0o600" and seen["dir_mode"] == "0o700" and not tok.exists() and len(seen["token"]) >= 40, seen)
        check("시작 안내에 토큰 값 없음", seen["token"] not in "\n".join(outs))
        SEEN.extend(outs)
        all_codes.append(seen["token"])                          # 그 서버 토큰도 기록 · 상태 파일에 없어야 한다
        collect(e)

    print("7. 본문으로 바꿀 수 없는 것 — 422 (입력값을 되돌려 주지 않는다)")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        for k, v in (("exec_python", "/usr/bin/python3"), ("data_root", "/tmp"), ("model", "x"), ("limits", {"cost_usd": 9}),
                     ("by", "terminal"), ("steps", []), ("prompt_version", "agent_v1"), ("real_data", "/tmp")):
            r = e.req("POST", "/handoffs", json={"run": e.run.name, k: v})
            check(f"생성 본문에 {k} → 422", r.status_code == 422, r.text)
        for run in ("../x", "/abs/run_x", "run_../..", "run_a/b", "x" * 80):
            r = e.req("POST", "/handoffs", json={"run": run})
            check(f"run {run[:20]!r} → 422", r.status_code == 422)
        check("생성 0 · 실행 0", not list((e.run / "handoff").glob("http_*.json")) if (e.run / "handoff").exists() else True)
        hid = e.awaiting()
        st = e.state(hid)
        for k, v in (("by", "terminal"), ("channel", "terminal"), ("steps", []), ("at", "x")):
            r = e.req("POST", f"/handoffs/{hid}/approval", json={"decision": "approve", "plan_id": st["plan_id"],
                                                                  "plan_hash": st["plan_hash"], "code": e.code(), k: v})
            check(f"승인 본문에 {k} → 422 · 응답에 승인 코드 없음", r.status_code == 422 and e.code() not in r.text, r.text)
        check("422 들로 실행 0 · 승인 대기 유지", not e.real() and e.state(hid)["state"] == "awaiting_approval")
        collect(e)

    print("8. 서버 재시작 — 승인 대기 유지 · 새 코드 · 옛 코드 거부 · 진행 중이던 것은 interrupted")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        old = e.code()
        e.new_app()                                                  # 같은 데이터 뿌리로 새 앱 = 다시 켜짐
        st = e.state(hid)
        check("다시 켠 뒤 awaiting_approval 유지 · 새 코드 안내", st["state"] == "awaiting_approval" and e.code() != old
              and "다시 켰다" in e.out[-1], st["state"])
        r = e.approve(hid, code=old)
        check("옛 코드 → 401 · 실행 0 · 틀림 1", r.status_code == 401 and not e.real() and e.state(hid)["code_failures"] == 1, r.text)
        r = e.approve(hid)
        check("새 코드 → 202 → completed", r.status_code == 202 and e.state(hid)["state"] == "completed", e.state(hid)["state"])
        collect(e)
    with tempfile.TemporaryDirectory() as tmp:                       # 실행 중 서버가 죽은 것을 흉내 — 새 볼륨
        e = Env(tmp)
        hid2 = e.awaiting()
        sp = e.run / "handoff" / f"http_{hid2}.json"
        sf = json.loads(sp.read_text())
        sf["state"] = "executing"
        sp.write_text(json.dumps(sf))
        check("(흉내) 잠금이 남아 있다", (e.run / "handoff" / ".http_lock").exists())
        e.new_app()
        check("executing → interrupted(다시 실행 안 함) · 죽은 잠금 정리", e.state(hid2)["state"] == "interrupted"
              and not (e.run / "handoff" / ".http_lock").exists() and not e.real())
        r = e.create()
        check("서버가 죽은 뒤 같은 run 재요청 → 202 → 승인 대기", r.status_code == 202
              and e.state(r.json()["id"])["state"] == "awaiting_approval", r.text)
        collect(e)

    print("9. 같은 run 겹침 · 죽은 잠금 · 서버 전체 상한 429")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp, runs=3, max_handoffs=2)
        hid = e.awaiting()
        r = e.create()
        check("승인 대기 중인 run 에 또 POST → 409(잠금)", r.status_code == 409 and "끝나지 않은" in r.text, r.text)
        e.new_app()                                                  # 다시 켜도 승인 대기의 잠금은 살아 있다
        check("다시 켠 뒤에도 살아 있는 잠금 유지 → 409", e.create().status_code == 409)
        (e.runs[1] / "handoff").mkdir(exist_ok=True)
        (e.runs[1] / "handoff" / ".http_lock").write_text(json.dumps({"id": "h_dead"}))
        r1 = e.create(e.runs[1])
        check("주인 없는 잠금(상태 파일 없음) → 정리하고 202", r1.status_code == 202, r1.text)
        r2 = e.create(e.runs[2])
        check("다시 켠 뒤 2건째(다른 run) → 202", r2.status_code == 202, r2.text)
        check("다른 run 두 건 모두 승인 대기까지(작업자 1개가 차례로)",
              [e.state(r.json()["id"])["state"] for r in (r1, r2)] == ["awaiting_approval"] * 2)
        r = e.create(e.runs[0])
        check("상한(2건) 뒤 → 429 — 잠금(409)보다 먼저 · 새 상태 파일 0", r.status_code == 429
              and len(list(e.runs[0].glob("handoff/http_*.json"))) == 1, r.text)
        check("상한은 서버 한 번 시작마다 — 다시 켜면 다시 받는다(상태는 409 · 잠금)", e.new_app() and e.create(e.runs[0]).status_code == 409)
        collect(e)

    print("10. 지문 변경 → stale · 만료 → 410 · 실제 데이터 자리 · 승인 코드")
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        h = json.loads((e.run / "attempts.json").read_text())
        (e.run / "attempts.json").write_text(json.dumps([{"stage": "G0", "verdict": "PASS"}] + h))
        r = e.approve(hid)
        check("계획 뒤 attempts.json 바뀜 → 409 stale · 실행 0", r.status_code == 409 and e.state(hid)["state"] == "stale"
              and not e.real(), r.text)
        check("stale 뒤 다시 승인 → 409(다시 승인해도 통과 못 함)", e.approve(hid).status_code == 409)
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        e.clock.skip(hours=13)
        r = e.approve(hid)
        check("13시간 뒤 승인 → 410 expired · 실행 0", r.status_code == 410 and e.state(hid)["state"] == "expired" and not e.real(),
              r.text)
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp, expire_hours=24)
        hid = e.awaiting()
        e.clock.skip(hours=13)
        check("시작 인자 expire_hours=24 → 13시간 뒤 승인 202", e.approve(hid).status_code == 202)
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        e.over = {"real_data": e.vol / "data"}
        e.new_app()
        hid = e.awaiting()
        n_out = len(e.out)
        r = e.approve(hid)
        st = e.state(hid)
        check("실제 데이터 자리 → resume 거부 · 실행 0 · 승인 대기로 돌아감(새 코드) · 대기 파일 미사용",
              r.status_code == 202 and st["state"] == "awaiting_approval" and "실행 가능한 세계" in (st["last_refusal"] or "")
              and not e.real() and len(e.out) == n_out + 1 and not list((e.run / "handoff").glob("*.consumed")), st)
    with tempfile.TemporaryDirectory() as tmp:
        e = Env(tmp)
        hid = e.awaiting()
        st = e.state(hid)
        r = e.req("POST", f"/handoffs/{hid}/approval", json={"decision": "approve", "plan_id": st["plan_id"],
                                                              "plan_hash": st["plan_hash"]})
        check("승인 코드 없음 → 422 · 실행 0", r.status_code == 422 and not e.real(), r.text)
        good = e.code()
        for i in range(1, CODE_MAX_FAILURES + 1):
            r = e.approve(hid, code=f"wrong-code-{i}")
            if i < CODE_MAX_FAILURES:
                check(f"틀린 코드 {i}번째 → 401 · 승인 대기 유지", r.status_code == 401 and e.state(hid)["state"] == "awaiting_approval")
        check(f"{CODE_MAX_FAILURES}번째 → 401 · invalidated", r.status_code == 401 and e.state(hid)["state"] == "invalidated", r.text)
        r = e.approve(hid, code=good)
        check("무효 뒤 맞는 코드 → 409 · 실행 0 · 잠금 풀림", r.status_code == 409 and not e.real()
              and not (e.run / "handoff" / ".http_lock").exists(), r.text)
        check("응답에 틀린 코드 · 맞는 코드 문자열 없음", not any("wrong-code" in s or good in s for s in SEEN))
        collect(e)

    print("11. 토큰 · 승인 코드 전수 검사 — 응답 · run/handoff/* · 상태 파일 · 역할표 · 로그")
    secrets_ = [TOKEN] + all_codes
    check(f"승인 코드 {len(all_codes) - 1}개 · 토큰 2개 모았다", len(all_codes) >= 8)
    check(f"응답 {len(SEEN)}개에 없음", not [s for s in secrets_ if any(s in t for t in SEEN)])
    check(f"파일 {len(files)}개(결정 · trace · 대기 · 상태 · 표지 · 잠금 · 역할표)에 없음", not [s for s in secrets_ if any(s in t for t in files)])
    check(f"로그 {len(LOGS)}줄에 없음 · 로그가 있긴 하다", LOGS and not [s for s in secrets_ if any(s in t for t in LOGS)])
    check("키(GEMINI) 값 · 개인 경로가 응답 · 기록에 없음", not any(FAKE_KEY in t for t in SEEN + files)
          and not any("/Users/someone" in t for t in SEEN + files))
    check("resume.py 에는 승인을 만드는 코드가 없다(HTTP 층만 GrantedApproval 을 만든다)",
          "GrantedApproval(" not in (REPO / "tools/handoff/agent/resume.py").read_text()
          and "RS.GrantedApproval(" in (REPO / "tools/handoff/http/app.py").read_text())

    same = Path(EXEC_PY).resolve() == Path(sys.executable).resolve()
    print("\n" + ("✅ 전부 통과" if OK else "❌ 실패 있음")
          + f" (실행용 인터프리터: {'이 인터프리터' if same else '다른 인터프리터 ' + Path(EXEC_PY).name})")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
