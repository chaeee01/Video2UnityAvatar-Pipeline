#!/usr/bin/env python3
"""보는 판단 자리 — 사람에게 붙이는 볼 프레임(view_frames) · 사람의 보는 판단 기록(record_view_check.py) 시험.

  python3 tests/test_handoff_view_check.py

가짜 볼륨(임시 폴더)만 쓴다 — 실제 run · ~/data 에 쓰지 않는다. LLM · 네트워크 · Blender 를 부르지 않는다.
지키는 것: 볼 프레임은 결정 기록에만 가고 모델이 받는 글(history · 도구 응답 · trace)은 한 글자도 바뀌지 않는다.
view_check 는 given(inputs · context) · view() · 에이전트 조회 도구에 실리지 않는다.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))
import test_handoff_agent as TA                                                             # noqa: E402
from handoff import record_view_check as RV                                                 # noqa: E402
from handoff.agent import loop as L, record as RC, redact as RD                             # noqa: E402
from handoff.agent import view_frames as VF                                                 # noqa: E402
from handoff.agent.approval import TerminalApprover                                         # noqa: E402
from handoff.agent.model_fake import ScriptedModel                                          # noqa: E402
from handoff.agent.prompt import system_prompt                                              # noqa: E402
from handoff.agent.world import LiveWorld                                                   # noqa: E402
from handoff.situation import build_given                                                   # noqa: E402
from handoff.view import view                                                               # noqa: E402

OK = True
CH, CLIP, KEY = TA.CH, TA.CLIP, TA.KEY
MOT = f"06_rig/{CH}_rig/motions/{CLIP}"
ESC = [[("view", {})], [("rules_check", {})],
       [("decide", {"type": "escalate", "args": {"kind": "other", "detail": "기준 2"}, "reason": "무릎 늘어남 — 사람이 재생 화면으로",
                    "basis": ["view.top_pairs"], "unsure": True})]]


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:400] if got != '' else ''}")


def make_seat(tmp, f_max10=108, frames=240, front=240, side=None):
    """G4 늘어남 CHECK(최다 쌍 L_Hip|L_Knee — 5-4b 단계 밖)로 멈춘 run = 보는 판단 자리. front/side = 재생 프레임 장수(None 이면 폴더 없음)."""
    vol, run = TA.make_vol(tmp)
    d = vol / "data"
    gf = run / "gates" / f"g4_{KEY}_try1.json"
    g4 = json.loads(gf.read_text())
    g4["frames"] = frames
    g4["edges"] = {"verdict": "CHECK", "reasons": ["0.10 넘게 늘어난 엣지 139 > 10"], "max05": 300, "max10": 139, "longest": 0.1666,
                   "f_max10": f_max10, "top_pairs": {"L_Hip|L_Knee": 101}}
    g4["ground"] = {"verdict": "PASS", "reasons": []}
    g4["verdict"] = "CHECK"
    gf.write_text(json.dumps(g4, ensure_ascii=False))
    hist = json.loads((run / "attempts.json").read_text())
    hist[-1].update(parts={"edges": "CHECK", "sweep": "N/A", "ground": "PASS"}, reasons=g4["edges"]["reasons"])
    (run / "attempts.json").write_text(json.dumps(hist, ensure_ascii=False))
    for sub, n in (("_playback", front), ("_playback_side", side)):
        if n is None:
            continue
        p = d / MOT / sub
        p.mkdir(parents=True)
        for i in range(n):
            (p / f"{i:04d}.png").write_bytes(b"")
    return vol, run


def run_agent(vol, run, steps=ESC):
    w = LiveWorld(run, vol / "data", REPO, runner=lambda argv, env: (0, ""), real_data=vol.parent / "진짜_data")
    sysp, _ = system_prompt("agent_v2")
    a = L.Agent(ScriptedModel(steps), w, TerminalApprover(input_fn=lambda _p: "", print_fn=lambda *_: None), sysp, today="2026-12-04")
    a.run(f"인계: run {run.name}, 인계 G4-edges")
    return a, w


def dump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def evidence(rec, key):
    return [e[key] for e in rec["label"]["evidence"] if key in e]


def rv(argv):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = RV.main(argv)
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1
        buf.write(str(e.code))
    return rc, buf.getvalue()


def main():
    print("1. 보는 판단 자리 — 결정 기록에 view_frames (정면 있음 · 측면 없음)")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        a, w = run_agent(vol, run)
        check("보는 판단 자리 · 결정 escalate", a.decision["action"]["type"] == "escalate", a.decision)
        h0, t0, l0 = dump(a.history), dump(a.trace()), dump(a.log)
        dec, tr = RC.write(a, run, w.given, "fake", "agent_v2", "t", roots=w.roots)
        check("history · trace · 도구 기록이 write 전후 바이트 같음", (h0, t0, l0) == (dump(a.history), dump(a.trace()), dump(a.log)))
        rec, trace = json.loads(dec.read_text()), tr.read_text()
        vf = evidence(rec, "view_frames")
        check("view_frames 한 항목", len(vf) == 1, rec["label"]["evidence"])
        vf = vf[0]
        check("프레임 f_max10 ±6 = [102, 108, 114]", vf["frames"] == [102, 108, 114] and vf["gap"] == 6, vf)
        check("정면: data 기준 상대 경로 · 파일 3개 · stale 아님", vf["front"] == {
            "root": "data", "dir": f"{MOT}/_playback/", "exists": True, "count": 240,
            "files": ["0102.png", "0108.png", "0114.png"], "stale": False}, vf["front"])
        check("측면: 없음 + 만드는 명령(--view side, <data> 상대 경로)", vf["side"]["exists"] is False
              and f"--blend <data>/{MOT}/animated.blend --out <data>/{MOT}/_playback_side/ --view side" in vf["side"]["make"], vf["side"])
        check("결정 기록이 schema.json 통과", not TA.schema_errors(rec), TA.schema_errors(rec))
        txt = dec.read_text()
        check("결정 기록에 임시 폴더 절대 경로 · 개인 경로 없음", tmp not in txt and not RD.leaks(txt), RD.leaks(txt))
        check("trace · history · 도구 응답에 볼 프레임 없음", all("view_frames" not in s and "_playback/0" not in s
                                                         for s in (trace, dump(a.history), dump(a.log))))
        check("터미널 한 줄", VF.summary(vf) == f"볼 프레임(사람용 — 모델은 보지 않음): f_max10 108 · 프레임 [102, 108, 114] · "
              f"정면 <data>/{MOT}/_playback/{{0102,0108,0114}}.png · 측면 없음 — render_playback.py 로 만들 수 있다(결정 기록 view_frames.make)",
              VF.summary(vf))

    print("2. 모델이 받는 글 — 재생 프레임이 있을 때와 없을 때 history 바이트가 같다")
    hs = []
    for front in (240, None):
        with tempfile.TemporaryDirectory() as tmp:
            vol, run = make_seat(tmp, front=front, side=front)
            a, w = run_agent(vol, run)
            RC.write(a, run, w.given, "fake", "agent_v2", "t", roots=w.roots)
            hs.append((dump(a.history), dump(a.log)))
    check("history · 도구 기록 같음", hs[0] == hs[1])

    print("3. 보는 판단 자리가 아니면 붙이지 않는다 (G4 바닥 정상 흐름)")
    with tempfile.TemporaryDirectory() as tmp:
        a, w, run, _, _ = TA.agent(tmp, TA.NORMAL)
        dec, _ = RC.write(a, run, w.given, "fake", "agent_v1", "t", roots=w.roots)
        rec = json.loads(dec.read_text())
        check("view_frames 없음 · evidence 그대로", not evidence(rec, "view_frames")
              and [list(e) for e in rec["label"]["evidence"]] == [["trace"], ["exec_python", "source"]], rec["label"]["evidence"])

    print("4. 경계 — f_max10 None · 클립 끝 · 프레임 수 불일치 · stale · 데이터 뿌리 없음")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp, f_max10=None)
        g = build_given(run, vol / "data", CH)[0]
        vf = VF.view_frames(g, vol / "data")
        check("f_max10 None → 번호 없음 · 사유", vf["frames"] == [] and "None" in vf["why"] and "files" not in vf["front"], vf)
    for f, want in ((237, [231, 237]), (3, [3, 9]), (0, [0, 6]), (239, [233, 239])):
        with tempfile.TemporaryDirectory() as tmp:
            vol, run = make_seat(tmp, f_max10=f)
            vf = VF.view_frames(build_given(run, vol / "data", CH)[0], vol / "data")
            check(f"f{f} → {want} (클립 0~239 밖은 잘라 낸다)", vf["frames"] == want
                  and vf["front"]["files"] == [f"{x:04d}.png" for x in want], vf["frames"])
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp, front=239)
        vf = VF.view_frames(build_given(run, vol / "data", CH)[0], vol / "data")
        check("239장 ≠ 240프레임 → 번호를 대지 않는다", "files" not in vf["front"] and "불일치" in vf["front"]["why"], vf["front"])
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        os.utime(vol / "data" / MOT / "_playback" / "0000.png", (1_000_000, 1_000_000))
        vf = VF.view_frames(build_given(run, vol / "data", CH)[0], vol / "data")
        check("재생 프레임이 blend 보다 오래됨 → stale", vf["front"]["stale"] is True and "오래" in vf["front"]["stale_why"]
              and "blend 보다 오래됨" in VF.summary(vf), vf["front"])
        g = build_given(run, vol / "data", CH)[0]
        vf = VF.view_frames(g, None)
        check("데이터 뿌리 없음 → exists None(확인 못 함)", vf["front"]["exists"] is None, vf["front"])

    print("5. CLI(main.py) — 터미널에 볼 프레임 한 줄")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        p = subprocess.run([sys.executable, str(REPO / "tools" / "handoff" / "agent" / "main.py"), "--run", str(run),
                            "--data-root", str(vol / "data"), "--model", "fake-rule-policy", "--prompt-version", "agent_v2",
                            "--non-interactive", "--real-data", str(Path(tmp) / "진짜_data")],
                           capture_output=True, text=True, env={**os.environ, "GEMINI_API_KEY": TA.FAKE_KEY})
        line = [x for x in p.stdout.splitlines() if "볼 프레임" in x]
        check("종료 0 · 한 줄 · 상대 경로", p.returncode == 0 and len(line) == 1 and f"<data>/{MOT}/_playback/{{0102,0108,0114}}.png" in line[0]
              and tmp not in line[0], p.stdout[-800:] + p.stderr[-400:])

    print("6. record_view_check.py — dry-run · 쓰기 · 덮어쓰지 않음 · 에이전트 기록 연결")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        base = ["--run", str(run), "--data-root", str(vol / "data"), "--action", "seam_smooth", "--visible", "yes",
                "--screen", "unity_game_camera", "--motion", "playback", "--frames", "102,108", "--date", "2026-12-04",
                "--distance", "게임 카메라 기본 거리 · 정면"]
        rc, out = rv(base + ["--dry-run"])
        check("dry-run → 0 · 내용 출력 · 파일 없음", rc == 0 and '"view_check"' in out and "dry-run" in out
              and not (run / "handoff").exists(), out[-300:])
        rc, out = rv(base)
        files = sorted((run / "handoff").glob("decision_human_*.json"))
        check("쓰기 → 0 · decision_human_*.json 한 개", rc == 0 and len(files) == 1, out)
        rec = json.loads(files[0].read_text())
        check("schema.json 통과 · decided_by human · set live", not TA.schema_errors(rec) and rec["label"]["decided_by"] == {"kind": "human"}
              and rec["set"] == "live", TA.schema_errors(rec))
        check("view_check 한 겹 · 칸 그대로", rec["label"]["evidence"] == [{"view_check": {
            "visible": True, "screen": "unity_game_camera", "motion": "playback", "frames": [102, 108], "by": "user",
            "date": "2026-12-04", "distance": "게임 카메라 기본 거리 · 정면", "note": None}}], rec["label"]["evidence"])
        check("조치 seam_smooth · 규칙 답 없음 · 사유는 코드 문구", rec["label"]["action"] == {"type": "seam_smooth", "args": {}}
              and rec["label"]["rule_id"] is None and rec["label"]["reason"] == "사람의 보는 판단 — 보임(unity_game_camera)", rec["label"])
        first = files[0].read_bytes()
        a, w = run_agent(vol, run)                                   # 에이전트 기록이 생긴 뒤 다시
        dec, _ = RC.write(a, run, w.given, "fake", "agent_v2", "t", roots=w.roots)
        rc, out = rv(base[:6] + ["--action", "accept", "--visible", "no", "--screen", "playback_frames"])
        files = sorted((run / "handoff").glob("decision_human_*.json"))
        rec2 = json.loads(files[-1].read_text())
        check("두 번째 기록은 새 파일 · 첫 기록 바이트 그대로", rc == 0 and len(files) == 2 and files[0].read_bytes() == first)
        check("에이전트 기록 연결 · accept 는 gate edges", {"agent_record": f"handoff/{dec.name}"} in rec2["label"]["evidence"]
              and rec2["label"]["action"] == {"type": "accept", "args": {"gate": "edges"}} and not TA.schema_errors(rec2), rec2["label"])

        real = RV.datetime

        class Fixed(real):                                            # 같은 이름이 이미 있으면 멈춘다(덮어쓰지 않음)
            @classmethod
            def now(cls, tz=None):
                return real(2026, 12, 4, 0, 0, 0)
        RV.datetime = Fixed
        try:
            rv(base)
            before = (run / "handoff" / "decision_human_20261204_000000_000000.json").read_bytes()
            rc, out = rv(base + ["--note", "다시"])
        finally:
            RV.datetime = real
        check("같은 이름 → 1 · 덮어쓰지 않음", rc == 1 and "덮어쓰지 않는다" in out
              and (run / "handoff" / "decision_human_20261204_000000_000000.json").read_bytes() == before, out)

    print("7. 닫힌 값 · 길이 · 가림 · 경로 검사")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        base = ["--run", str(run), "--data-root", str(vol / "data"), "--action", "escalate", "--visible", "no", "--screen", "video"]
        for extra, why in ((["--screen", "monitor"], "screen 밖"), (["--motion", "slow"], "motion 밖"), (["--by", "agent"], "by 밖"),
                           (["--distance", "가" * 201], "distance 201자"), (["--note", "가" * 501], "note 501자"),
                           (["--frames", "-1"], "음수 프레임"), (["--date", "12/04"], "날짜 형식")):
            with contextlib.redirect_stderr(io.StringIO()):
                rc, _ = rv(base + extra + ["--dry-run"])
            check(f"{why} → 2(인자 거부)", rc == 2)
        with contextlib.redirect_stderr(io.StringIO()):
            rc, _ = rv(base[:4] + ["--action", "approve_all", "--visible", "no", "--screen", "video", "--dry-run"])
        check("action 이 predict.ACTIONS 밖 → 2", rc == 2)
        rc, out = rv(base + ["--frames", "240", "--dry-run"])
        check("클립 프레임 수(240) 이상 → 멈춤", rc != 0 and "프레임 수" in out, out[-200:])
        rc, out = rv(["--run", str(vol / "data" / "x"), "--data-root", str(vol / "data")] + base[4:] + ["--dry-run"])
        check("runs/ 밖 run → 멈춤", rc != 0 and "runs" in out, out[-200:])
        rc, out = rv(base + ["--note", f"/Users/someone/a.mov · {TA.FAKE_KEY}", "--distance", f"{vol}/data/x", "--dry-run"])
        body = out.rsplit("(dry-run", 1)[0]
        rec = json.loads(body)
        check("자유 글의 개인 경로 · 키 가림 · redactions 기록 · escalate kind other", not RD.leaks(body, [TA.FAKE_KEY])
              and rec["label"]["redactions"] and rec["label"]["action"]["args"] == {"kind": "other"}
              and rec["label"]["evidence"][0]["view_check"]["distance"] == "<data>/x", rec["label"])

    print("8. view_check 는 에이전트 입력으로 흘러가지 않는다")
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        rc, _ = rv(["--run", str(run), "--data-root", str(vol / "data"), "--action", "accept", "--visible", "no",
                    "--screen", "unity_game_camera", "--note", "표식_보는판단_메모"])
        g = build_given(run, vol / "data", CH)
        check("given(inputs · context)에 없음", rc == 0 and len(g) == 1 and "view_check" not in dump(g)
              and "표식_보는판단_메모" not in dump(g) and "decision_human" not in dump(g))
        check("view() 출력에 없음", "view_check" not in dump(view(g[0])) and "표식" not in dump(view(g[0])))
        w = LiveWorld(run, vol / "data", REPO, real_data=vol.parent / "진짜_data")
        outs = dump([w.run_status(), w.attempts(), w.gate_result("G4"), w.rig_state(), w.view(), w.rules_check()])
        check("조회 도구 응답에 없음", "view_check" not in outs and "표식" not in outs and "decision_human" not in outs)

    print("9. 조치 뒤 기록 — 수용(accept_clip) 뒤 · 다시 판정 뒤 · 고침(--from) 뒤")
    # 오케스트레이터는 Blender 가 필요해 여기서 돌리지 않는다. 시도 이력 항목은 scripts/orchestrate.py 가 쓰는 모양 그대로 붙인다
    # (g4_verdict: G4 재판정 · do_from: --from 시작 즉시 FROM(사람 지시)). 수용 판정은 scripts/g4_rules.apply_acceptance 로 낸다.
    sys.path.insert(0, str(REPO / "scripts"))
    import g4_rules                                                                         # noqa: E402
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        d = vol / "data"
        roles = d / "06_rig" / CH / "clip_roles.json"
        gf = run / "gates" / f"g4_{KEY}_try1.json"
        base = ["--run", str(run), "--data-root", str(d), "--action", "accept", "--visible", "no", "--screen", "unity_game_camera"]
        r = json.loads(roles.read_text())
        r["clips"][KEY].pop("accepted", None)                     # 가짜 볼륨의 역할표에는 edges 수용이 이미 있다 — 비우고 시작
        roles.write_text(json.dumps(r, ensure_ascii=False))
        p = subprocess.run([sys.executable, str(REPO / "tools/review/accept_clip.py"), "--roles", str(roles), "--clip", KEY,
                            "--gate", "edges", "--g4", str(gf), "--reason", "시험 수용", "--date", "2026-12-04"],
                           capture_output=True, text=True)
        rc, out = rv(base + ["--dry-run"])
        check("수용 기록 뒤 · 다시 돌리기 전 → 기록할 수 있다", p.returncode == 0 and rc == 0, p.stderr[-200:])
        g4 = json.loads(gf.read_text())
        acc = json.loads(roles.read_text())["clips"][KEY]["accepted"]
        ev, er, _ = g4_rules.apply_acceptance("edges", "CHECK", g4["edges"]["reasons"],
                                              {"max10": g4["edges"]["max10"], "longest": g4["edges"]["longest"]}, acc)
        g4.update(verdict="ACCEPTED", edges={**g4["edges"], "verdict": ev, "reasons": er})
        kept = run / "gates" / f"g4_{KEY}_try2.json"
        kept.write_text(json.dumps(g4, ensure_ascii=False))
        hist = json.loads((run / "attempts.json").read_text())
        (run / "attempts.json").write_text(json.dumps(hist + [{
            "stage": "G4", "verdict": "ACCEPTED", "parts": {"edges": ev, "sweep": "N/A", "ground": "PASS"}, "reasons": er,
            "gate_json": str(kept), "elapsed_s": 1.0, "at": "2026-12-04T10:00:00"}], ensure_ascii=False))
        rc, out = rv(base + ["--dry-run"])
        check("다시 판정(ACCEPTED) 뒤 → 멈춤 · '멈추지 않았다' · 인계 []", ev == "ACCEPTED" and rc != 0
              and "멈추지 않았다" in out and "[]" in out, out[-200:])
        check("  쓴 파일 없음", not (run / "handoff").exists() or not list((run / "handoff").glob("decision_human_*")))
    with tempfile.TemporaryDirectory() as tmp:
        vol, run = make_seat(tmp)
        base = ["--run", str(run), "--data-root", str(vol / "data"), "--action", "seam_smooth", "--visible", "yes",
                "--screen", "blender_playback"]
        cf = vol / "data" / "06_rig" / CH / "character.json"
        cfg = json.loads(cf.read_text())
        cfg["seam_smooth"] = {"L_Hip|L_Knee": 2}                    # 고침 — character.json 만 고치고 아직 --from 은 안 돌림
        cf.write_text(json.dumps(cfg, ensure_ascii=False))
        rc, _ = rv(base + ["--dry-run"])
        check("고침 전(character.json 만 고친 때도 같다 — 시도 이력이 그대로) → 기록할 수 있다", rc == 0)
        hist = json.loads((run / "attempts.json").read_text())
        (run / "attempts.json").write_text(json.dumps(hist + [{
            "stage": "BAKE", "verdict": "FROM(사람 지시)", "redo": ["BAKE", "G4", "CLIPFBX"], "markers": [], "moves": [],
            "at": "2026-12-04T10:00:00"}], ensure_ascii=False))
        rc, out = rv(base + ["--dry-run"])
        check("--from BAKE 시작 뒤 → 멈춤 · '멈추지 않았다' · 인계 []", rc != 0 and "멈추지 않았다" in out and "[]" in out, out[-200:])

    print("\n전부 통과" if OK else "\n실패 있음")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
