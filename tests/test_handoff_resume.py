#!/usr/bin/env python3
"""승인된 대기 계획 실행(tools/handoff/agent/resume.py) — HTTP 승인 창구 1단계. 가짜 모델 · 가짜 실행기, LLM · 네트워크 호출 없음.

  python3 tests/test_handoff_resume.py

대기 파일은 진짜 루프(비대화형 승인자 PendingApprover)로 만든다 — 가짜 볼륨(G4 바닥 CHECK, test_handoff_agent 와 같은 것)에서
조회 → 계획 → 승인 요청까지. 계획 시점 지문은 2단계의 승인자가 적을 자리라, 여기서는 시험이 직접 계산해 넣는다.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))
from handoff.agent import approval as AP, loop as L, record as RC, resume as RS          # noqa: E402
from handoff.agent.model_fake import ScriptedModel                                         # noqa: E402
from handoff.agent.prompt import system_prompt                                             # noqa: E402
from handoff.agent.world import LiveWorld                                                  # noqa: E402
from test_handoff_agent import CH, FAKE_KEY, KEY, NORMAL, fake_runner, make_vol, schema_errors   # noqa: E402

OK = True
KW = {"model_id": "fake-scripted", "prompt_version": "agent_v2", "commit": "test"}


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:500] if got != '' else ''}")


def real(calls):
    return [c for c in calls if "--dry-run" not in c]


def plan_until_pending(tmp, exec_python=None):
    """루프를 승인 요청까지 돌려 대기 파일을 만든다. 반환: vol, run, 대기 파일, 대기 때 결정 기록, 계획 시점 지문."""
    vol, run = make_vol(tmp, extra_log=FAKE_KEY)
    calls = []
    w = LiveWorld(run, vol / "data", REPO, runner=fake_runner(run, calls), real_data=Path(tmp) / "진짜_data",
                  exec_python=exec_python)
    pend = run / "handoff" / "pending_test.json"
    a = L.Agent(ScriptedModel(NORMAL[:5]), w, AP.PendingApprover(pend), system_prompt()[0], today="2026-12-01")
    a.run("인계")
    assert a.pending is not None and pend.exists(), a.decision
    assert not real(calls), calls
    dec, _ = RC.write(a, run, w.given, "fake-scripted", "agent_v2", "test", roots=w.roots)
    return vol, run, pend, dec, RS.run_fingerprint(w)


def resume_world(tmp, vol, run, calls, after="PASS", real_data=None, exec_python=None, runner=None):
    return LiveWorld(run, vol / "data", REPO, runner=runner or fake_runner(run, calls, after),
                     real_data=real_data or (Path(tmp) / "진짜_data"), exec_python=exec_python)


def grant(pend, **over):
    p = json.loads(Path(pend).read_text())
    d = {"by": "user", "at": "2026-12-01T12:00:00", "channel": "http", "plan_id": p["plan_id"], "plan_hash": p["plan_hash"]}
    d.update(over)
    return RS.GrantedApproval(**d)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def roles(vol):
    return json.loads((vol / "data" / "06_rig" / CH / "clip_roles.json").read_text())["clips"][KEY]


def main():
    os.environ["GEMINI_API_KEY"] = FAKE_KEY
    os.environ.pop("GOOGLE_API_KEY", None)

    print("1. 정상 — 대기 파일 → HTTP 승인 → 2단계 실행 → G4 바닥 PASS → 새 결정 기록")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, dec0, fp = plan_until_pending(tmp)
        dec0_sha = sha(dec0)
        calls = []
        w = resume_world(tmp, vol, run, calls)
        r = RS.execute_pending(w, pend, grant(pend), fp, **KW)
        rs = real(calls)
        check("status completed · 실행함", r["status"] == "completed" and r["executed"], r)
        check("실행 2단계: set_clip_option → orchestrate --resume --from BAKE", len(rs) == 2 and "set_clip_option.py" in rs[0][1]
              and rs[1][-2:] == ["--from", "BAKE"], rs)
        check("역할표 사본 bake.ground_align = true", roles(vol)["bake"]["ground_align"] is True)
        check("검사 순서 — 한 번만 → 승인 인자 → 대기 파일 해시 → 명령 틀 재생성 → 지문 → 실행 가능 · 인터프리터 → 사용 표지",
              [c["check"] for c in r["checks"]] == ["한 번만", "승인 인자", "대기 파일 해시", "명령 틀 재생성", "run 상태 지문",
                                                    "실행 가능한 세계 · 인터프리터", "사용 표지"], [c["check"] for c in r["checks"]])
        rec = json.loads(Path(r["record"]).read_text())
        check("새 결정 기록 schema.json 통과", not schema_errors(rec), schema_errors(rec))
        lab = rec["label"]
        check("결정 = rebake_ground_align · unsure 아님 · outcome PASS", lab["action"]["type"] == "rebake_ground_align"
              and not any(e.get("unsure") for e in lab["evidence"]) and lab["outcome"]["part_verdict"] == "PASS", lab)
        check("승인 칸 — by user · HTTP 승인 · 계획 해시 앞 16자", lab["approval"]["by"] == "user" and "HTTP 승인" in lab["approval"]["text"]
              and json.loads(pend.read_text())["plan_hash"][:16] in lab["approval"]["text"], lab["approval"])
        ev = {k: v for e in lab["evidence"] for k, v in e.items()}
        check("evidence — 승인(by · at · 창구 http · 해시 64자) · 대기 파일 · 실행 단계 종료 코드",
              ev["approval"]["channel"] == "http" and len(ev["approval"]["plan_hash"]) == 64 and ev["pending"] == "handoff/pending_test.json"
              and [s["rc"] for s in ev["execution"]["steps"]] == [0, 0] and ev["execution"]["stopped_at"] is None, ev)
        check("decided_by — 모델 · 프롬프트 판 agent_v2", lab["decided_by"]["model"] == "fake-scripted"
              and lab["decided_by"]["prompt_version"] == "agent_v2", lab["decided_by"])
        check("대기 때 결정 기록은 그대로(덮지 않음)", sha(dec0) == dec0_sha and Path(r["record"]) != dec0)
        check("사용 표지 파일 생김", RS.consumed_marker(pend).exists())
        texts = Path(r["record"]).read_text() + Path(r["trace"]).read_text() + json.dumps(r, ensure_ascii=False, default=str)
        check("기록 · trace · 반환값에 키 없음 · 개인 경로 없음", FAKE_KEY not in texts and str(Path.home()) + "/" not in
              texts.replace("[가림", ""), "")

    print("2. 대기 파일 argv 변조")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        ap = grant(pend)
        p = json.loads(pend.read_text())
        p["steps"][1]["argv"][-1] = "S2"                     # --from BAKE → --from S2, 해시는 그대로
        pend.write_text(json.dumps(p, ensure_ascii=False))
        calls = []
        r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, ap, fp, **KW)
        check("해시 그대로 두고 argv 만 바꿈 → 대기 파일 해시에서 거부 · 실행 0", r["status"] == "refused" and "대기 파일 해시" in r["why"]
              and not real(calls), r["why"])
        h = AP.plan_hash(p["steps"])
        p["plan_hash"], p["plan_id"] = h, h[:12]           # 해시까지 다시 계산한 변조 + 그 해시로 승인
        pend.write_text(json.dumps(p, ensure_ascii=False))
        r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend), fp, **KW)
        check("해시까지 고친 변조(승인도 그 해시) → 명령 틀 재생성에서 거부 · 실행 0", r["status"] == "refused"
              and "명령 틀 재생성" in r["why"] and not real(calls), r["why"])
        check("역할표 그대로", roles(vol)["bake"]["ground_align"] is False)

    print("3. 승인 해시 불일치")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        good = json.loads(pend.read_text())["plan_hash"]
        calls = []
        r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend, plan_hash=("0" if good[0] != "0" else "1") + good[1:]),
                               fp, **KW)
        check("한 글자 다른 해시 → 승인 인자에서 거부 · 실행 0", r["status"] == "refused" and "승인 인자" in r["why"] and not real(calls), r["why"])
        r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend, plan_hash="abc"), fp, **KW)
        check("64자 16진수가 아닌 해시 → 거부", r["status"] == "refused" and not real(calls), r["why"])

    print("4. run 상태 지문")
    for label, mutate in (("attempts.json", lambda run, vol: (run / "attempts.json").write_text(      # 마지막 시도(인계)는 그대로
                              json.dumps([{"stage": "G0", "verdict": "PASS", "note": "끼운 기록"}]
                                         + json.loads((run / "attempts.json").read_text()), ensure_ascii=False))),
                          ("run.json", lambda run, vol: (run / "run.json").write_text(
                              json.dumps({**json.loads((run / "run.json").read_text()), "note": "x"}))),
                          ("done", lambda run, vol: (run / "done" / "G4.done").write_text("")),
                          ("clip_roles.json", lambda run, vol: (vol / "data" / "06_rig" / CH / "clip_roles.json").write_text(
                              (vol / "data" / "06_rig" / CH / "clip_roles.json").read_text() + "\n"))):
        with tempfile.TemporaryDirectory() as tmp:
            vol, run, pend, _, fp = plan_until_pending(tmp)
            mutate(run, vol)
            calls = []
            r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend), fp, **KW)
            check(f"계획 뒤 {label} 바뀜 → 지문에서 거부(바뀐 부분 이름) · 실행 0", r["status"] == "refused" and "지문" in r["why"]
                  and label in r["why"] and not real(calls), r["why"])
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls = []
        r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend), None, **KW)
        check("계획 시점 지문이 없으면 거부 · 실행 0", r["status"] == "refused" and "지문이 없다" in r["why"] and not real(calls), r["why"])

    print("5. 실제 데이터 자리")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls = []
        r = RS.execute_pending(resume_world(tmp, vol, run, calls, real_data=vol / "data"), pend, grant(pend), fp, **KW)
        check("실제 데이터 뿌리와 같은 자리 → 거부 · 실행 0 · 사용 표지 없음", r["status"] == "refused" and "실제 데이터" in r["why"]
              and not real(calls) and not RS.consumed_marker(pend).exists(), r["why"])

    print("6. 모듈 없는 인터프리터(계획 뒤 실행용 인터프리터가 바뀜)")
    with tempfile.TemporaryDirectory() as tmp:
        py = Path(tmp) / "py_exec"
        py.write_text(f"#!/bin/sh\nexec {sys.executable} \"$@\"\n")
        py.chmod(0o755)
        vol, run, pend, _, fp = plan_until_pending(tmp, exec_python=str(py))
        py.write_text('#!/bin/sh\necho \'{"missing": ["numpy"]}\'\nexit 0\n')
        calls = []
        r = RS.execute_pending(resume_world(tmp, vol, run, calls, exec_python=str(py)), pend, grant(pend), fp, **KW)
        check("precheck 실패 → 거부 · 실행 0", r["status"] == "refused" and "numpy" in r["why"] and not real(calls), r["why"])

    print("7. 승인 인자 없음 · 형식이 다른 승인")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        p = json.loads(pend.read_text())
        calls = []
        for label, ap in (("없음(None)", None),
                          ("dict", {"by": "user", "at": "x", "channel": "http", "plan_id": p["plan_id"], "plan_hash": p["plan_hash"]}),
                          ("터미널 승인 객체(approval.Approval)", AP.Approval(p["plan_id"], p["plan_hash"], "terminal", "x", "yes")),
                          ("창구 terminal", grant(pend, channel="terminal")),
                          ("창구 simulated", grant(pend, channel="simulated")),
                          ("by 빈칸", grant(pend, by=" "))):
            r = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, ap, fp, **KW)
            check(f"승인 {label} → 거부 · 실행 0", r["status"] == "refused" and "승인 인자" in r["why"] and not real(calls), r["why"])
        src = (REPO / "tools" / "handoff" / "agent" / "resume.py").read_text()
        check("resume.py 안에서 승인을 만들지 않는다(GrantedApproval( 호출 0) · 명령줄 입구 없음(__main__ 0)",
              "GrantedApproval(" not in src and "__main__" not in src and "argparse" not in src)

    print("8. 첫 단계 성공 뒤 둘째 실패")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls = []
        base = fake_runner(run, calls)

        def failing(argv, env):
            if "orchestrate.py" in argv[1] and "--dry-run" not in argv:
                calls.append(list(argv))
                return 1, "[오류] BAKE 실패 — 가짜\n"
            return base(argv, env)
        r = RS.execute_pending(resume_world(tmp, vol, run, calls, runner=failing), pend, grant(pend), fp, **KW)
        check("status stopped · 단계 2 에서 멈춤", r["status"] == "stopped" and "단계 2" in r["why"], r)
        check("역할표는 실제로 바뀌어 있다(되돌리지 않음)", roles(vol)["bake"]["ground_align"] is True)
        rec = json.loads(Path(r["record"]).read_text())
        ev = {k: v for e in rec["label"]["evidence"] for k, v in e.items()}["execution"]
        check("기록에서 읽힌다 — 단계별 종료 코드 [0, 1] · 멈춘 단계 2 · 역할표를 바꾼 단계 [1] · '역할표는 이미 바뀌었다'",
              [s["rc"] for s in ev["steps"]] == [0, 1] and ev["stopped_at"] == 2 and ev["role_table_changed_by_steps"] == [1]
              and "역할표는 이미 바뀌었다" in ev["note"] and "역할표는 이미 바뀌었다" in rec["label"]["reason"], ev)
        check("결정 = escalate · unsure · schema 통과", rec["label"]["action"]["type"] == "escalate"
              and {"unsure": True} in rec["label"]["evidence"] and not schema_errors(rec), schema_errors(rec))

    print("8b. 역할표 도구 단계의 종료 코드 2(argparse 인자 오류) — 통과로 보지 않는다")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        roles_before = sha(vol / "data" / "06_rig" / CH / "clip_roles.json")
        calls = []
        base = fake_runner(run, calls)

        def argerr(argv, env):
            if argv[1].endswith(RS.ROLE_TOOLS) and "--dry-run" not in argv:
                calls.append(list(argv))
                return 2, "usage: set_clip_option.py ... error: 가짜 인자 오류\n"
            return base(argv, env)
        r = RS.execute_pending(resume_world(tmp, vol, run, calls, runner=argerr), pend, grant(pend), fp, **KW)
        check("status stopped · 단계 1 에서 멈춤 · 종료 코드 2", r["status"] == "stopped" and r["steps"][-1]["n"] == 1
              and r["steps"][-1]["rc"] == 2, r)
        check("둘째 단계(오케스트레이터) 실행 0", len(r["steps"]) == 1
              and not [c for c in real(calls) if "orchestrate.py" in c[1]], real(calls))
        check("역할표 그대로(바이트 같음) · '역할표는 이미 바뀌었다' 없음",
              sha(vol / "data" / "06_rig" / CH / "clip_roles.json") == roles_before and "역할표는 이미" not in r["why"], r["why"])
        check("오케스트레이터 단계의 2 는 여전히 통과(사람 개입 · 판정은 뒤에서)", RS._passing("orchestrate.py") == (0, 2)
              and all(RS._passing(t) == (0,) for t in RS.ROLE_TOOLS))

    print("9. 판정 확인 못 함 — after() None · 새 G4 판정 없음")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls = []
        w = resume_world(tmp, vol, run, calls)
        w.after = lambda: None                                # G4 부분 판정이 없는 인계(S5 의 set_role)와 같은 반환
        r = RS.execute_pending(w, pend, grant(pend), fp, **KW)
        rec = json.loads(Path(r["record"]).read_text())
        check("after() None → unverified(완료 아님) · '판정 확인 못 함 — 사람 확인' · unsure · schema 통과",
              r["status"] == "unverified" and "판정 확인 못 함" in rec["label"]["reason"] and {"unsure": True} in rec["label"]["evidence"]
              and rec["label"]["outcome"] is None and not schema_errors(rec), (r["status"], rec["label"]["reason"][:200]))
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls = []

        def no_g4(argv, env):
            calls.append(list(argv))
            if "orchestrate.py" in argv[1]:
                return 2, "BAKE 앞에서 사람 개입 — 가짜\n"
            return fake_runner(run, [])(argv, env)
        r = RS.execute_pending(resume_world(tmp, vol, run, calls, runner=no_g4), pend, grant(pend), fp, **KW)
        check("종료 코드 2 · 새 G4 시도 없음(예전 G4 만 남음) → unverified — 예전 판정을 결과로 읽지 않는다",
              r["status"] == "unverified" and "새 G4 판정" in r["why"], r["why"])

    print("10. 같은 판정 · PASS 아닌 변화")
    for after, want in (("CHECK", "escalated"), ("FAIL", "changed")):
        with tempfile.TemporaryDirectory() as tmp:
            vol, run, pend, _, fp = plan_until_pending(tmp)
            calls = []
            r = RS.execute_pending(resume_world(tmp, vol, run, calls, after=after), pend, grant(pend), fp, **KW)
            rec = json.loads(Path(r["record"]).read_text())
            check(f"재판정 {after} → {want} · schema 통과", r["status"] == want and not schema_errors(rec), (r["status"], r["why"]))

    print("11. 같은 대기 파일로 두 번 — 차례로 · 동시에")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls = []
        r1 = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend), fp, **KW)
        n1 = len(real(calls))
        r2 = RS.execute_pending(resume_world(tmp, vol, run, calls), pend, grant(pend), RS.run_fingerprint(
            resume_world(tmp, vol, run, [])), **KW)
        check("두 번째(지문을 지금 값으로 맞춰도) → '한 번만' 에서 거부 · 실행 늘지 않음", r1["status"] == "completed"
              and r2["status"] == "refused" and "한 번만" in r2["why"] and len(real(calls)) == n1 == 2, r2["why"])
    with tempfile.TemporaryDirectory() as tmp:
        vol, run, pend, _, fp = plan_until_pending(tmp)
        calls, results = [], []
        gate = threading.Barrier(4)
        base = fake_runner(run, calls)

        def slow(argv, env):
            return base(argv, env)
        worlds = [resume_world(tmp, vol, run, calls, runner=slow) for _ in range(4)]

        def go(w):
            gate.wait()
            results.append(RS.execute_pending(w, pend, grant(pend), fp, **KW))
        ts = [threading.Thread(target=go, args=(w,)) for w in worlds]
        [t.start() for t in ts]
        [t.join() for t in ts]
        done = [r for r in results if r["executed"]]
        check("4개 동시 → 실행 1번 · 나머지 거부 · 실제 단계 2개", len(done) == 1 and len(real(calls)) == 2
              and all(r["status"] == "refused" for r in results if not r["executed"]), [r["status"] for r in results])

    print("결과:", "통과" if OK else "실패")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
