#!/usr/bin/env python3
"""인계 처리 에이전트 0단계 — live 상황 묶음(멈춘 run 폴더 → given) 시험. 가짜 데이터 루트 · 가짜 run.

  python3 tests/test_handoff_situation.py

평가 세트와 같은 situation 함수를 쓰는지(코드 공유), Pod 절대 경로가 run 폴더 기준으로 바뀌는지,
결정의 결과물이 given 에 들어가지 않는지, 멈추지 않은 run 은 빈 목록인지 본다. 미러 · Blender 불필요.
맥 미러의 실제 run 6건 대조는 tests/test_handoff_live.py (SKIP — 미러 필요).
"""
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
from handoff import situation as H      # noqa: E402

OK = True
RUN = "run_clipA_20261026_000000"


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:300] if got != '' else ''}")


def w(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, bytes):
        p.write_bytes(obj)
    else:
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False))


def s5_run(d, stitched=True, character=None):
    r = d / "runs" / RUN
    w(r / "run.json", {"name": "clipA", "video": "/workspace/data/00_raw/clipA.mp4", "started": "2026-10-26T09:00:00",
                       **({"track": "motion", "character": character} if character else {})})
    gate = {"gate": "S5", "version": 1, "name": "clipA_masked", "verdict": "FAIL", "reasons": ["끊김"], "warnings": ["트랙 2개"],
            "metrics": {"tracks": {"0": 50, "3": 100}, "chosen": "3", "chosen_frames": 100, "frames_expected": 192,
                        "coverage": 0.52, "gaps": 0, "stitch": None},
            "thresholds": {"coverage_min": 0.95}, "source": {"pkl": "/workspace/data/04_wham/clipA_masked/wham_output.pkl"}}
    w(r / "gates" / "gate_s5_try1.json", gate)
    w(r / "attempts.json", [
        {"stage": "G0", "verdict": "PASS"},
        {"stage": "S2", "n": 1, "verdict": "PASS", "gate_json": f"/workspace/data/runs/{RUN}/gates/gate_s2_try1.json",
         "at": "2026-10-26T09:01:00"},
        {"stage": "S5", "n": 1, "verdict": "FAIL", "reasons": ["끊김"], "params": {},
         "gate_json": f"/workspace/data/runs/{RUN}/gates/gate_s5_try1.json", "at": "2026-10-26T09:05:00"}])
    if stitched:
        w(d / "04_wham" / "clipA_masked" / "stitch.json",
          {"stitched": False, "reason": "공백이 3프레임을 넘는다", "seams": [{"after": 49, "before": 80}], "tracks": {}})
    w(d / "04_wham" / "clipA_masked" / "wham_output.pkl", b"x")
    w(d / "02_sam2" / "clipA" / "clipA_masked.mp4", b"x")
    return r


def g4_run(d):
    r = d / "runs" / RUN
    w(r / "run.json", {"name": "clipA", "video": "/vol/data/00_raw/clipA.mp4", "track": "motion", "character": "lst"})
    g4 = {"clip": "walk_a", "role": "move", "verdict": "CHECK", "gate": "G4", "version": 3, "frames": 96,
          "blend": "/vol/data/06_rig/lst_w/motions/clipA/animated.blend",
          "edges": {"verdict": "PASS", "reasons": []}, "sweep": {"verdict": "CHECK", "reasons": ["발 쓸기"]},
          "ground": {"verdict": "FAIL", "reasons": ["묻힘"]}}
    w(r / "gates" / "g4_clipA_try2.json", g4)
    w(r / "attempts.json", [
        {"stage": "G4", "verdict": "PASS", "parts": {"edges": "PASS", "sweep": "PASS", "ground": "PASS"},
         "gate_json": f"/vol/data/runs/{RUN}/gates/g4_clipA_try1.json"},
        {"stage": "G4", "verdict": "CHECK", "parts": {"edges": "PASS", "sweep": "CHECK", "ground": "FAIL"},
         "gate_json": f"/vol/data/runs/{RUN}/gates/g4_clipA_try2.json", "at": "2026-11-30T10:00:00"}])
    c = d / "06_rig" / "lst"
    w(c / "character_prev_20261020.json", {"rig_dir": "06_rig/lst_old", "date": "2026-10-20 10:00:00"})
    w(c / "character.json", {"version": 2, "character": "lst", "rig_dir": "06_rig/lst_w", "date": "2026-10-22 12:00:00"})
    w(c / "clip_roles.json", {"clips": {"walk_a": {"source": "clipA", "role": "move", "bake": {"ground_align": False},
                                                   "accepted": [{"gate": "sweep", "date": "2026-12-01"}]}}})
    rig = d / "06_rig" / "lst_w"
    w(rig / "transferred_params.json", {"part_constraint": {"islands": 3, "verts": 40}, "bfs_weld": None})
    w(rig / "transferred_smooth_params_crotch.json", {})
    w(rig / "motions" / "clipA" / "track_select.json", {"track": 0})     # 결정의 결과물 — given 에 들어가면 안 된다
    return r


def main():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "data"
        r = s5_run(d)
        out = H.build_given(r, d)
        check("S5 정지 run → given 1건", len(out) == 1 and out[0]["handoff"] == "S5", out)
        g = out[0]
        check("situation = 평가 세트와 같은 함수(s5_situation)의 결과",
              g["situation"] == H.s5_situation(json.loads((r / "gates" / "gate_s5_try1.json").read_text()),
                                                f"runs/{RUN}/gates/gate_s5_try1.json",
                                                json.loads((d / "04_wham/clipA_masked/stitch.json").read_text()),
                                                "04_wham/clipA_masked/stitch.json"), g["situation"])
        check("situation 필드 — verdict · metrics(6개) · reasons · warnings · source · stitch",
              list(g["situation"]) == ["verdict", "metrics", "reasons", "warnings", "source", "stitch"]
              and list(g["situation"]["metrics"]) == ["tracks", "chosen", "chosen_frames", "frames_expected", "coverage", "gaps"],
              list(g["situation"]))
        check("Pod 절대 경로 → run 폴더 기준 상대 경로", g["situation"]["source"] ==
              {"root": "data", "path": f"runs/{RUN}/gates/gate_s5_try1.json"}, g["situation"]["source"])
        check("date = 멈춘 시도의 at (결정일이 아니다)", g["date"] == "2026-10-26" and g["id"] == "s5-clipA-20261026", g)
        check("character 는 run.json 에 없으면 null (추측하지 않는다)", g["character"] is None)
        kinds = [x["kind"] for x in g["inputs"]]
        check("inputs 종류 — 평가 세트 s5_given 과 같은 순서", kinds ==
              ["gate_json", "attempts", "stitch_json", "masked_clip", "wham_pkl", "original_video"], kinds)
        check("경로에 절대 경로가 없다", "/workspace" not in json.dumps(g) and t not in json.dumps(g))
        check("character 인자를 주면 그것", H.build_given(r, d, character="walker")[0]["character"] == "walker")

    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "data"
        r = s5_run(d, stitched=False, character="lst")
        g = H.build_given(r, d)[0]
        check("stitch.json 이 없으면 situation 에 stitch 없음 · inputs 에도 없음", "stitch" not in g["situation"]
              and "stitch_json" not in [x["kind"] for x in g["inputs"]])
        check("새 run 은 run.json 의 character", g["character"] == "lst")

    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "data"
        r = g4_run(d)
        out = H.build_given(r, d)
        check("G4 CHECK/FAIL 부분마다 given 1건 (sweep · ground)", [x["handoff"] for x in out] == ["G4-sweep", "G4-ground"],
              [x["handoff"] for x in out])
        g = out[0]
        src = json.loads((r / "gates" / "g4_clipA_try2.json").read_text())
        check("situation = g4_situation (마지막 G4 시도의 판정 파일)",
              g["situation"] == H.g4_situation(src, {"root": "data", "path": f"runs/{RUN}/gates/g4_clipA_try2.json"}))
        ctx = g["context"]
        check("context.rig = character.json 의 rig_dir", ctx["rig"] == "lst_w", ctx)
        check("context.rig_repairs = 리그 폴더의 기록", ctx["rig_repairs"]["part_constraint"] == {"islands": 3, "verts": 40}
              and ctx["rig_repairs"]["seam_smooth"] == ["crotch"], ctx["rig_repairs"])
        check("context.rig_history = prev · 지금 포인터 (시각 순)", [h["rig"] for h in ctx["rig_history"]] == ["lst_old", "lst_w"])
        check("context.role = 판정 파일의 role", ctx["role"] == "move")
        check("context.ground_align = 역할표 bake.ground_align (live 출처)", ctx["ground_align"] is False
              and ctx["ground_align_source"]["path"] == "06_rig/lst/clip_roles.json", ctx)
        dump = json.dumps(out, ensure_ascii=False)
        check("결정의 결과물(track_select.json · accepted)이 given 에 없다", "track_select" not in dump and "accepted" not in dump)
        check("절대 경로 없음", "/vol/" not in dump and t not in dump)

    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / "data"
        r = d / "runs" / RUN
        w(r / "run.json", {"name": "clipA"})
        w(r / "attempts.json", [{"stage": "S5", "verdict": "PASS"}, {"stage": "BAKE", "verdict": "OK(게이트 없음)"}])
        check("인계 자리가 아닌 run → 빈 목록", H.build_given(r, d) == [])

    print("\n" + ("✅ 전체 통과" if OK else "❌ 실패 있음"))
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
