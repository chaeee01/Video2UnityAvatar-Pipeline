"""상황 묶음 — 판정 파일 → given.situation, 그리고 멈춘 run 폴더 → given (live).

s5_situation · g4_situation 은 평가 세트 생성(tools/eval/build_handoff_cases.py)과 같은 함수다 — 평가 세트와 live 가
같은 situation 을 만들게 한 곳에 둔다(필드 · 키 순서를 바꾸면 평가 세트 재생성이 바이트 단위로 달라진다).

  python3 -m handoff.situation <run 폴더> --data-root <데이터 루트> [--character <캐릭터>]     (tools/ 에서)

live 묶음의 출처 (docs/HANDOFF_DECISIONS.md 1절 · 설계 보고 b):
  handoff · date   attempts.json 의 마지막 인계 시도(S5 FAIL · G4 CHECK/FAIL)의 stage · at (date = 멈춘 날 — 결정일이 아니다)
  clip             run.json 의 name
  character        run.json 의 character(2026-11-29~ 새 동작 run) → 인자 --character → 없으면 null (역할표를 거꾸로 찾지 않는다)
  situation        그 시도의 gate_json (Pod 절대 경로는 run 폴더 기준으로 바꾼다)
  context (G4)     지금 상태 = 멈춘 시점 — character.json 의 rig_dir · character_prev_*.json, 리그 폴더의 수리 기록,
                   판정 파일의 role, 역할표 bake.ground_align (평가 세트는 모션 폴더 ground_align.json 의 시각으로 본다 — 출처가 다르다)
읽기만 한다. 결정의 결과물(track_select.json · blend_seam.json · 수용 기록 · 다음 판정)은 given 에 넣지 않는다.
"""
import glob
import json
import os
from pathlib import Path

S5_METRICS = ("tracks", "chosen", "chosen_frames", "frames_expected", "coverage", "gaps")
G4_PARTS = ("edges", "sweep", "ground")
KIND = {"S5": "s5", "G4-edges": "g4edges", "G4-sweep": "g4sweep", "G4-ground": "g4ground"}


# ---------------------------------------------------------------- 평가 세트와 공유하는 함수
def s5_situation(g, gate_path, stitch=None, stitch_path=None):
    """gate_s5 판정(dict) + stitch.json(dict, 없으면 None) → situation. 경로는 data 뿌리 기준 상대 경로."""
    m = g["metrics"]
    sit = {"verdict": g["verdict"],
           "metrics": {k: m[k] for k in S5_METRICS},
           "reasons": g["reasons"], "warnings": g["warnings"],
           "source": {"root": "data", "path": gate_path}}
    if stitch is not None:
        sit["stitch"] = {"stitched": stitch.get("stitched"), "reason": stitch.get("reason"), "seams": stitch.get("seams"),
                         "source": {"root": "data", "path": stitch_path}}
    return sit


def g4_situation(d, source):
    """G4 판정(dict) → situation. source = {"root", "path"}."""
    parts = {}
    for k in G4_PARTS:
        if isinstance(d.get(k), dict):
            parts[k] = {kk: vv for kk, vv in d[k].items()}
    return {"verdict": d["verdict"], "parts": parts, "frames": d.get("frames"), "g4_version": d.get("version"),
            "source": source}


# ---------------------------------------------------------------- live
def _inp(kind, data, rel):
    return {"kind": kind, "root": "data", "path": rel, "exists": (Path(data) / rel).exists()}


def _rel_in_run(run_dir, abs_path):
    """attempts.json 의 gate_json(Pod 절대 경로일 수 있다) → 이 run 폴더 안 파일의 data 기준 상대 경로."""
    name = Path(abs_path).name
    sub = Path(abs_path).parent.name                    # gates
    return f"runs/{Path(run_dir).name}/{sub}/{name}"


def _data_rel(abs_path):
    if abs_path and "/data/" in abs_path:
        return abs_path.split("/data/", 1)[1]
    return None


def rig_history(data, char):
    rows = []
    base = Path(data) / "06_rig" / char
    for f in sorted(base.glob("character_prev_*.json")) + [base / "character.json"]:
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        rows.append({"rig": d["rig_dir"].split("/")[-1], "adopted": d.get("date"),
                     "source": {"root": "data", "path": str(f.relative_to(data))}})
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["adopted"] or ""):
        if (r["rig"], r["adopted"]) not in seen:
            seen.add((r["rig"], r["adopted"]))
            out.append(r)
    return out


def rig_repairs(data, rig):
    tp = f"06_rig/{rig}/transferred_params.json"
    if not (Path(data) / tp).exists():
        return None, f"리그 폴더에 transferred_params.json 이 없다 ({rig})"
    d = json.loads((Path(data) / tp).read_text())
    pc = d.get("part_constraint") or {}
    smooth = [os.path.basename(f)[len("transferred_smooth_params_"):-5]
              for f in sorted(glob.glob(str(Path(data) / f"06_rig/{rig}/transferred_smooth_params_*.json")))]
    return {"part_constraint": {"islands": pc.get("islands"), "verts": pc.get("verts")},
            "seam_smooth": smooth, "bfs_weld": d.get("bfs_weld"), "source": {"root": "data", "path": tp}}, None


def g4_context(data, char, d):
    ctx = {}
    cfg_f = Path(data) / "06_rig" / (char or "") / "character.json"
    if char and cfg_f.exists():
        cfg = json.loads(cfg_f.read_text())
        rig = cfg["rig_dir"].split("/")[-1]
        ctx["rig"] = rig
        ctx["rig_source"] = "character.json 의 rig_dir (live — 멈춘 시점의 포인터)"
        rep, why = rig_repairs(data, rig)
        ctx["rig_repairs"] = rep
        if why:
            ctx["rig_repairs_note"] = why
        ctx["rig_history"] = rig_history(data, char)
    else:
        ctx["rig"] = None
        ctx["rig_note"] = "캐릭터를 모른다(run.json · 인자에 없음) — 리그 확인 불가"
        ctx["rig_repairs"] = None
        ctx["rig_history"] = []
    if "role" in d:
        ctx["role"] = d["role"]
        ctx["role_source"] = "판정 파일의 role (그때 역할표에서 읽은 값, null = 역할 미지정)"
    else:
        ctx["role"] = None
        ctx["role_note"] = "판정 파일에 role 이 없다"
    roles_f = Path(data) / "06_rig" / (char or "") / "clip_roles.json"
    entry = None
    if char and roles_f.exists():
        entry = (json.loads(roles_f.read_text()).get("clips") or {}).get(d.get("clip"))
    ga = ((entry or {}).get("bake") or {}).get("ground_align") if entry else None
    ctx["ground_align"] = ga if isinstance(ga, bool) else None
    if ctx["ground_align"] is None:
        ctx["ground_align_note"] = "역할표에 그 클립의 bake.ground_align 이 없다 — 확인 불가"
    ctx["ground_align_source"] = {"root": "data", "path": f"06_rig/{char}/clip_roles.json",
                                  "key": f"clips.{d.get('clip')}.bake.ground_align"}
    return ctx


def _given(handoff, date, clip, character, situation, inputs, context=None):
    g = {"id": f"{KIND[handoff]}-{clip}-{date.replace('-', '')}", "date": date, "clip": clip, "character": character,
         "handoff": handoff, "situation": situation, "inputs": inputs, "inputs_checked": date}
    if context is not None:
        g["context"] = context
    return g


def build_given(run_dir, data, character=None, inputs_checked=None):
    """멈춘 run 폴더 → given 목록. 마지막 인계 시도가 없으면 []. G4 는 CHECK/FAIL 인 부분마다 한 건."""
    run_dir, data = Path(run_dir), Path(data)
    meta = json.loads((run_dir / "run.json").read_text()) if (run_dir / "run.json").exists() else {}
    hist = json.loads((run_dir / "attempts.json").read_text()) if (run_dir / "attempts.json").exists() else []
    clip = meta.get("name") or run_dir.name
    char = meta.get("character") or character
    last = hist[-1] if hist else {}
    out = []
    if last.get("stage") == "S5" and last.get("verdict") == "FAIL" and last.get("gate_json"):
        rel = _rel_in_run(run_dir, last["gate_json"])
        g = json.loads((data / rel).read_text())
        st = f"04_wham/{clip}_masked/stitch.json"
        stitch = json.loads((data / st).read_text()) if (data / st).exists() else None
        ins = [_inp("gate_json", data, rel), _inp("attempts", data, f"runs/{run_dir.name}/attempts.json")]
        if stitch is not None:
            ins.append(_inp("stitch_json", data, st))
        video = Path(meta.get("video") or f"{clip}.mp4").name
        ins += [_inp("masked_clip", data, f"02_sam2/{clip}/{clip}_masked.mp4"),
                _inp("wham_pkl", data, f"04_wham/{clip}_masked/wham_output.pkl"),
                _inp("original_video", data, f"00_raw/{video}")]
        date = (last.get("at") or meta.get("started") or "")[:10]
        out.append(_given("S5", date, clip, char, s5_situation(g, rel, stitch, st), ins))
    elif last.get("stage") == "G4" and last.get("verdict") in ("CHECK", "FAIL") and last.get("gate_json"):
        rel = _rel_in_run(run_dir, last["gate_json"])
        d = json.loads((data / rel).read_text())
        sit = g4_situation(d, {"root": "data", "path": rel})
        date = (last.get("at") or "")[:10]
        ins = [_inp("g4_json", data, rel)]
        mot = _data_rel(d.get("blend") or d.get("anim"))
        if mot:
            mot = mot[:-len("/animated.blend")] if mot.endswith("/animated.blend") else mot.rstrip("/")
            for sub, kind in (("_playback", "playback_frames"), ("_playback_side", "playback_frames_side")):
                if (data / mot / sub).is_dir():
                    ins.append(_inp(kind, data, f"{mot}/{sub}/"))
        ctx = g4_context(data, char, d)
        for part in G4_PARTS:
            if (sit["parts"].get(part) or {}).get("verdict") in ("CHECK", "FAIL"):
                out.append(_given(f"G4-{part}", date, clip, char, sit, ins, ctx))
    for g in out:
        if inputs_checked:
            g["inputs_checked"] = inputs_checked
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="멈춘 run 폴더 → 인계 상황 묶음(given) JSON")
    ap.add_argument("run")
    ap.add_argument("--data-root", required=True)
    ap.add_argument("--character")
    a = ap.parse_args()
    print(json.dumps(build_given(a.run, os.path.expanduser(a.data_root), a.character), ensure_ascii=False, indent=1))
