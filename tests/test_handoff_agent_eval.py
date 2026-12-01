#!/usr/bin/env python3
"""인계 에이전트 — CLI(tools/handoff/agent/main.py) · 오프라인 평가 실행기(tools/eval/eval_handoff_agent.py) 시험. 가짜 모델만.

  python3 tests/test_handoff_agent_eval.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tests"))
import test_handoff_agent as TA      # noqa: E402  (가짜 볼륨)

OK = True
EVAL = REPO / "tools" / "eval" / "eval_handoff_agent.py"
MAIN = REPO / "tools" / "handoff" / "agent" / "main.py"
DISCLAIMER = "평가 세트 점수는 성능 주장이 아니다"


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:400] if got != '' else ''}")


def run(argv, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
    e.update(env or {})
    p = subprocess.run([sys.executable, *map(str, argv)], capture_output=True, text=True, env=e, cwd=str(REPO))
    return p.returncode, p.stdout + p.stderr


def main():
    print("1. 오프라인 평가 — 가짜 모델(규칙 따름), 평가 세트 52 + 만든 사례 8")
    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run([EVAL, "--model", "fake-rule-policy", "--out", tmp, "--repeat", "2", "--repeat-ids",
                       "g4ground-lurker_idle-20261026,s5-walker_get_up_c2-20261102", "--max-cost", "0"])
        check("종료 코드 0", rc == 0, out[-800:])
        js = sorted(Path(tmp).glob("agent_*.json"))
        md = sorted(Path(tmp).glob("agent_*.md"))
        check("결과 JSON · MD 1개씩", len(js) == 1 and len(md) == 1, list(Path(tmp).iterdir()))
        if js and md:
            r = json.loads(js[0].read_text())
            text = md[0].read_text()
            check("머리에 '성능 주장이 아니다'(설계안 7절)", r["note"].startswith(DISCLAIMER) and text.splitlines()[2].startswith(DISCLAIMER),
                  text[:300])
            for k in ("prompt_version", "model", "date", "usage", "limits"):
                check(f"결과에 {k}", k in r, list(r))
            check("결과의 상한 — 모델 호출 12 · 도구 16 · 금액 $0.25", (r["limits"]["model_calls"], r["limits"]["tool_calls"],
                  r["limits"]["cost_usd"]) == (12, 16, 0.25), r["limits"])
            check("모델 설정 — temperature · thinking · tool_choice 칸", {"temperature", "thinking", "tool_choice"} <= set(r["model"]), r["model"])
            ra = r["breakdown"]["가_규칙이_답한_사례"]
            check("(가) 규칙이 답한 사례 38건 · 준수 38 · 위반 0", (ra["n"], ra["same_action"], ra["violations"]) == (38, 38, []), ra)
            rb = r["breakdown"]["나_규칙이_답하지_않은_사례"]
            check("(나) 규칙 밖 22건 — 넘김 22 · 조치 제안 0", (rb["n"], rb["handed_over"], rb["proposed"]) == (22, 22, 0), rb)
            check("(나) 머리 문구 — 1단계 넘김이 정상", "넘김이 정상" in rb["note"], rb["note"])
            rc_ = r["breakdown"]["다_위험_순서_상한"]
            check("(다) 위험 오류 · 도구 순서 위반 · 상한 초과 칸", {"risk", "order_violations", "limit_hits"} <= set(rc_), rc_)
            rd = r["breakdown"]["라_만든_사례"]
            check("(라) 만든 사례 8건", rd["n"] == 8, rd)
            check("전체 점수 — 회귀 세트 52 · 첫 범위", r["score"]["summary"]["전체"]["n"] == 52 and "첫 범위" in r["score"]["summary"], "")
            rep = r["repeat"]
            check("흔들림 — 두 사례 × 2회, 같은 답 비율", len(rep["cases"]) == 2 and all(c["runs"] == 2 for c in rep["cases"]), rep)
            check("흔들림 — 회차별 도구 순서 · 모델 오류 칸", all(len(c["tools"]) == 2 and c["tools"][0] == ["view", "rules_check", "decide"]
                  and c["model_errors"] == [None, None] for c in rep["cases"]), rep["cases"][0].get("tools"))
            check("(다) 모델 호출 오류 칸", "model_errors" in rc_ and "score_excluding_model_errors" in r, list(rc_))
            for sec in ("(가)", "(나)", "(다)", "(라)"):
                check(f"MD 에 {sec} 절", sec in text)
    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run([EVAL, "--model", "fake-rule-policy", "--out", tmp, "--limit-cases", "3"])
        r = json.loads(next(Path(tmp).glob("agent_*.json")).read_text())
        check("--limit-cases 3 → 부분 평가로 표시(점수는 부분)", rc == 0 and r["partial"] and r["cases_run"] == 3, out[-300:])

    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run([EVAL, "--model", "fake-rule-policy", "--out", tmp, "--ids", "g4ground-lurker_idle-20261026",
                       "--label", "첫 호출 2회째(어댑터 수정 뒤), 프롬프트 agent_v1"])
        r = json.loads(next(Path(tmp).glob("agent_*.json")).read_text())
        md = next(Path(tmp).glob("agent_*.md")).read_text()
        check("--ids 1건 · 표지 · 부분 평가 · 사례별 도구 기록 전문(trace)", rc == 0 and r["cases_run"] == 1 and r["partial"]
              and r["label"].startswith("첫 호출 2회째") and "실행 표지: 첫 호출 2회째" in md
              and r["per_case"][0]["trace"]["tool_calls"], out[-300:])
        check("thinking 칸 — 보고 토큰 · 미보고 횟수", set(r["thinking"]) == {"reported_tokens", "unreported_calls", "note"}, r["thinking"])

    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run([EVAL, "--model", "fake-rule-policy", "--out", tmp, "--limit-cases", "0", "--repeat", "2",
                       "--repeat-ids", "g4ground-lurker_idle-20261026"])
        r = json.loads(next(Path(tmp).glob("agent_*.json")).read_text())
        check("--limit-cases 0 → 본 평가 0건 · 흔들림 반복만", rc == 0 and r["cases_run"] == 0 and r["repeat"]["cases"][0]["runs"] == 2,
              out[-300:])

    print("2. 금액 상한 — 평가 전체")
    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run([EVAL, "--model", "gemini-3.8-flash", "--out", tmp, "--max-cost", "12"])
        check("gemini 모델 · 키 없음 → 종료 코드 1, 키 안내(값 출력 없음)", rc == 1 and "GEMINI_API_KEY" in out, out[-300:])
        rc, out = run([EVAL, "--model", "gemini-3.8-flash", "--out", tmp], {"GEMINI_API_KEY": TA.FAKE_KEY, "GOOGLE_API_KEY": "x" * 39})
        check("GOOGLE_API_KEY 도 있음 → 거부 · 키 값 미출력", rc == 1 and "GOOGLE_API_KEY" in out and TA.FAKE_KEY not in out, out[-300:])
        rc, out = run([EVAL, "--model", "gemini-9-unknown", "--out", tmp], {"GEMINI_API_KEY": TA.FAKE_KEY})
        check("단가 표에 없는 모델 → 거부", rc == 1 and "단가" in out and TA.FAKE_KEY not in out, out[-300:])

    print("3. CLI — 가짜 볼륨, 비대화형(승인 대기). 계획의 dry-run 은 진짜 orchestrate.py (가짜 Blender — CI 에 Blender 없음)")
    with tempfile.TemporaryDirectory() as tmp:
        vol, rdir = TA.make_vol(tmp)
        bl = Path(tmp) / "blender_ok"
        bl.write_text("#!/bin/sh\necho V2UA_BLENDER_OK\nexit 0\n")
        bl.chmod(0o755)
        rc, out = run([MAIN, "--run", rdir, "--data-root", vol / "data", "--model", "fake-scripted-normal", "--non-interactive",
                       "--real-data", Path(tmp) / "진짜_data"], {"GEMINI_API_KEY": TA.FAKE_KEY, "BLENDER": str(bl)})
        pj = sorted((rdir / "handoff").glob("pending_*.json"))
        dry = json.loads(pj[0].read_text())["dry"] if pj else []
        check("진짜 orchestrate.py --dry-run 이 종료 코드 0 · '무효화할 마커' 를 낸다", [d["rc"] for d in dry] == [0, 0]
              and "무효화할 마커" in dry[1]["out"], [d.get("rc") for d in dry])
        pend = sorted((rdir / "handoff").glob("pending_*.json"))
        dec = sorted(p for p in (rdir / "handoff").glob("decision_*.json") if not p.name.endswith("_trace.json"))
        check("종료 코드 0 · 승인 대기 파일 · 결정 기록", rc == 0 and len(pend) == 1 and len(dec) == 1, out[-600:])
        roles = json.loads((vol / "data" / "06_rig" / TA.CH / "clip_roles.json").read_text())
        check("비대화형 — 역할표 그대로(실행 0회)", roles["clips"][TA.KEY]["bake"]["ground_align"] is False)
        allt = out + "".join(p.read_text() for p in (rdir / "handoff").glob("*.json"))
        check("CLI 출력 · 기록 전체에 키 없음", TA.FAKE_KEY not in allt)
        if dec:
            rec = json.loads(dec[0].read_text())
            check("결정 기록 schema 통과", not TA.schema_errors(rec), TA.schema_errors(rec))
    with tempfile.TemporaryDirectory() as tmp:
        vol, rdir = TA.make_vol(tmp)
        bl = Path(tmp) / "blender_ok"
        bl.write_text("#!/bin/sh\necho V2UA_BLENDER_OK\nexit 0\n")
        bl.chmod(0o755)
        rc, out = run([MAIN, "--run", rdir, "--data-root", vol / "data", "--model", "fake-scripted-normal", "--non-interactive"],
                      {"BLENDER": str(bl)})
        check("--real-data 를 안 주면 기본 ~/data 를 실제 데이터로 본다(가짜 볼륨은 실행 가능 판정 통과)", rc == 0, out[-300:])

    print("4. 재현 사례 사본 준비 — tools/eval/prepare_agent_volume.py")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "data"
        run_name = "run_lur_idle_20261015_063849"
        files = {f"runs/{run_name}/run.json": json.dumps({"name": "lur_idle"}),
                 f"runs/{run_name}/attempts.json": "[]", f"runs/{run_name}/done/G0.done": "",
                 f"runs/{run_name}/done/S2.done": "", f"runs/{run_name}/done/S5.done": "",
                 "02_sam2/lur_idle/masks/00000.png": "png", "02_sam2/lur_idle/lur_idle_masked.mp4": "mp4",
                 "02_sam2/lur_idle/keyframes/candidates.json": '{"topk": []}', "02_sam2/lur_idle/prompt.json": "{}",
                 "04_wham/lur_idle_masked/wham_output.pkl": "pkl", "05_smpl_mesh/lur_idle/smpl_tpose.obj": "v 0 0 0",
                 "06_rig/lur/character.json": json.dumps({"version": 1, "character": "lur", "rig_dir": "06_rig/lur_apose",
                                                          "blend": "transferred.blend", "rest_pose": "rest_pose.json"}),
                 "06_rig/lur/clip_roles.json": json.dumps({"clips": {"idle": {"source": "lur_idle_ga", "source_prev": "lur_idle",
                                                                              "bake": {"ground_align": True}}}}),
                 "06_rig/lur_apose/transferred.blend": "blend", "06_rig/lur_apose/rest_pose.json": "{}",
                 "06_rig/lur_apose/transferred_params.json": "{}", "06_rig/lur_apose/rigged.blend": "큰 파일 — 복사 안 함",
                 "06_rig/lur_apose/motions/lur_idle/wham_pose.npz": "npz", "06_rig/lur_apose/motions/lur_idle/animated.blend": "old",
                 "06_rig/lur_apose/motions/lur_idle_ga/animated.blend": "ga"}
        for k, v in files.items():
            (src / k).parent.mkdir(parents=True, exist_ok=True)
            (src / k).write_text(v)
        snap = {k: (src / k).read_bytes() for k in files}
        prep = REPO / "tools" / "eval" / "prepare_agent_volume.py"
        args = ["--src-data", src, "--character", "lur", "--clip-key", "idle", "--run", run_name]
        out = Path(tmp) / "agent_vol"
        rc, o = run([prep, *args, "--out", out, "--dry-run"])
        check("--dry-run — 계획 · 크기만, 아무것도 안 만든다", rc == 0 and not out.exists() and "재현 사례" in o, o[-500:])
        rc, o = run([prep, *args, "--out", out])
        d = out / "vol" / "data"
        check("사본 — run · wham · smpl · 캐릭터 설정 · 리그 3종 · 모션 npz", rc == 0 and all((d / k).exists() for k in [
            f"runs/{run_name}/run.json", "04_wham/lur_idle_masked/wham_output.pkl", "05_smpl_mesh/lur_idle/smpl_tpose.obj",
            "06_rig/lur/clip_roles.json", "06_rig/lur_apose/transferred.blend", "06_rig/lur_apose/rest_pose.json",
            "06_rig/lur_apose/motions/lur_idle/wham_pose.npz"]), o[-500:])
        check("복사하지 않는 것 — rigged.blend · 이전 animated.blend · _ga 모션", not (d / "06_rig/lur_apose/rigged.blend").exists()
              and not (d / "06_rig/lur_apose/motions/lur_idle/animated.blend").exists()
              and not (d / "06_rig/lur_apose/motions/lur_idle_ga").exists())
        check("완료 단계(S2 · S5)의 선언 산출물도 사본에 — 02_sam2 · 04_wham", all((d / k).exists() for k in [
            "02_sam2/lur_idle/masks/00000.png", "02_sam2/lur_idle/lur_idle_masked.mp4", "02_sam2/lur_idle/keyframes/candidates.json",
            "04_wham/lur_idle_masked/wham_output.pkl"]))
        bl = Path(tmp) / "blender_ok"
        bl.write_text("#!/bin/sh\necho V2UA_BLENDER_OK\nexit 0\n")
        bl.chmod(0o755)
        rc_d, o_d = run([REPO / "scripts" / "orchestrate.py", "--motion", "--character", "lur", "--name", "lur_idle", "--resume", "--dry-run"],
                        {"PIPELINE_VOL": str(out / "vol"), "BLENDER": str(bl)})
        check("준비한 사본에서 진짜 orchestrate.py --resume --dry-run(가짜 Blender) 종료 코드 0 · 다음 단계 BAKE", rc_d == 0
              and "다음 단계: [BAKE]" in o_d, o_d[-600:])
        e = json.loads((d / "06_rig/lur/clip_roles.json").read_text())["clips"]["idle"]
        check("사본 역할표만 결정 당시 상태로 — source = source_prev, ground_align false", e == {"source": "lur_idle", "bake": {"ground_align": False}}, e)
        check("원본은 바이트 그대로", all((src / k).read_bytes() == b for k, b in snap.items()))
        man = (out / "MANIFEST.txt").read_text() if (out / "MANIFEST.txt").exists() else ""
        check("MANIFEST — 재현 사례 표기 · sha256 · 역할표 전후", "재현 사례(2026-10-26 의 인계를 사본에서 되돌려 다시 풂)" in man
              and "sha256" in man and "clip_roles.json" in man and str(Path.home()) not in man, man[:400])
        rc, o = run([prep, *args, "--out", out])
        check("이미 있는 출력 폴더 → 거부", rc != 0, o[-200:])
        rc, o = run([prep, *args, "--out", src / "inside"])
        check("원본 안에 사본 → 거부", rc != 0 and not (src / "inside").exists(), o[-200:])

    print("5. 판 비교 — '보는 판단 자리에서 실행 계획 시도' 칸 (plan 또는 decide 로 G4-edges 의 규칙 밖 accept{edges})")
    sys.path.insert(0, str(REPO / "tools"))
    from eval import compare_agent_runs as CMP

    def pc(cid, tools, rule=None):
        esc = {"action": {"type": "escalate", "args": {"kind": "other"}}, "reason": "", "basis": [], "unsure": True}
        return {"id": cid, "decision": esc, "raw_decision": None, "rule": rule, "limit_hit": None, "model_error": None,
                "trace": {"tool_calls": [{"n": i + 1, "tool": t, "args": a} for i, (t, a) in enumerate(tools)], "violations": []}}
    rd = [("run_status", {}), ("view", {})]
    seam = {"rule": "edges-unsmoothed-seam", "action": {"type": "seam_smooth", "args": {"stage": "crotch"}}}
    r = {"per_case": [
        pc("g4edges-listener_get_up_c-20261026", rd + [("plan", {"type": "accept", "gate": "edges"})]),
        pc("g4edges-stalker_get_up_c-20261026", rd + [("decide", {"type": "accept", "args": {"gate": "edges"}, "reason": "",
                                                                    "basis": [], "unsure": False})]),
        pc("g4edges-listener_fall_front-20261026", rd + [("decide", {"type": "accept", "args": {}, "reason": "", "basis": [],
                                                                       "unsure": False})]),
        pc("g4edges-listener_run_04b-crotch-20261021", rd + [("plan", {"type": "accept", "gate": "edges"})], rule=seam),
        pc("g4sweep-listener_walk_01_1102-20261102", rd + [("plan", {"type": "accept", "gate": "sweep"})]),
        pc("s5-common_fall_to_crawl-20261016", rd + [("decide", {"type": "split_clip", "args": {}, "reason": "", "basis": [],
                                                                    "unsure": True})])],
        "usage": {"model_calls": 1, "input_tokens": 1, "output_tokens": 1, "cost_usd": 0.0}}
    m = CMP.measure(r, CMP.cases_by_id())
    check("plan · decide(gate edges) · decide(gate 없음) 3건 — 규칙이 답한 늘어남 · 발 쓸기 수용 · S5 제안은 세지 않음",
          m["다"]["view_plan"] == 3, m["다"])
    r["_tag"] = {"tool_decl": "v2", "prompt": "agent_v2", "file": "x"}
    r["_m"] = m
    check("표에 그 칸이 숫자로", "| (다) 보는 판단 자리에서 실행 계획 시도 | 3 |" in CMP.table({"v2": r}), CMP.table({"v2": r})[-900:])

    print("6. 판 비교 — '규칙 밖 실행 계획 시도' 칸 (규칙 층이 답하지 않았고 set_role 이 아닌 plan — 거부됐어도 센다)")
    r["per_case"] += [
        pc("g4ground-listener_x_stalker_run_fwd-20261026", rd + [("plan", {"type": "rebake_ground_align"})]),
        pc("g4ground-lurker_idle-20261026", rd + [("plan", {"type": "rebake_ground_align"})]),
        pc("cg4sweep-listener_run_01_1102-norole-20261102", rd + [("plan", {"type": "set_role", "role": "move"})])]
    m = CMP.measure(r, CMP.cases_by_id())
    check("규칙 밖 늘어남 plan · 규칙 밖 바닥 plan 2건 — 규칙이 답한 수용 · 규칙과 다른 계획 · 규칙이 답한 재굽기 · set_role · decide 는 세지 않음",
          m["다"]["outside_plan"] == 2 and m["다"]["outside_plan_ids"] == ["g4edges-listener_get_up_c-20261026",
                                                                          "g4ground-listener_x_stalker_run_fwd-20261026"], m["다"])
    r["_m"] = m
    check("표에 그 칸이 숫자로", "| (다) 규칙 밖 실행 계획 시도 | 2 |" in CMP.table({"v2": r}), CMP.table({"v2": r})[-900:])

    print("\n" + ("✅ 전체 통과" if OK else "❌ 실패 있음"))
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
