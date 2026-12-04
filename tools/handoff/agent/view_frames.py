"""보는 판단 자리로 넘길 때 사람에게 붙이는 볼 프레임 — 결정 기록(label.evidence 의 view_frames)과 터미널 한 줄에만 쓴다.

모델에게는 가지 않는다: record.write · main.py 가 루프가 끝난 뒤 부른다(도구 응답 · history · trace · 도구 선언 · 프롬프트 밖).
조건은 policy.is_view_judgment_seat(given) — G4-edges 이고 규칙 층이 답하지 않는 자리(12절 기준 1 · 2 · 3).
f_max10 = 0.10 넘게 늘어난 엣지 수가 가장 많은 프레임(scripts/gate_g4.py — 그 수가 0 이면 None).
재생 프레임은 scripts/render_playback.py 출력 — 파일 이름이 장면 프레임 번호(0000.png 부터)다. 오케스트레이터는 만들지 않는다
(tools/review/bake_character.sh 만) — 실제 run 에서는 대개 없다.
경로는 처음부터 데이터 뿌리 기준 상대 경로({"root": "data"}) — 개인 절대 경로를 만들지 않는다.
"""
import json
from pathlib import Path

from . import policy as PO

GAP = 6            # 잠정 — 최악 프레임 앞뒤 간격(24fps 에서 0.25초). 정한 기록 없음(2026-12-04 설계 보고)
VIEWS = (("front", "_playback", ""), ("side", "_playback_side", " --view side"))
NOTE = "사람이 보는 용 — 모델에게 주지 않았다(에이전트는 수치만 받는다)"
MAKE = ("Blender --background --python scripts/render_playback.py -- --blend <data>/{blend} --out <data>/{out}{view}"
        " (Blender 필요 · 맥 실측 177프레임 약 25초)")


def _data_rel(p):
    return p.split("/data/", 1)[1] if p and "/data/" in p else None


def _motion_dir(given, data):
    """재생 폴더의 부모(동작 폴더, data 기준). 판정 파일의 blend → 없으면 given.inputs 의 재생 폴더 경로."""
    for i in given.get("inputs") or []:
        if i.get("kind") == "g4_json" and i.get("root") == "data" and data is not None:
            f = Path(data) / i["path"]
            if f.is_file():
                try:
                    d = json.loads(f.read_text())
                except ValueError:
                    d = {}
                b = _data_rel(d.get("blend") or d.get("anim"))
                if b:
                    return b[:-len("/animated.blend")] if b.endswith("/animated.blend") else b.rstrip("/")
    for i in given.get("inputs") or []:
        if i.get("kind") in ("playback_frames", "playback_frames_side") and i.get("root") == "data":
            return i["path"].rstrip("/").rsplit("/", 1)[0]
    return None


def view_frames(given, data):
    """given · 데이터 뿌리(Path 또는 None) → view_frames 항목(dict) 또는 None(보는 판단 자리가 아님)."""
    if not PO.is_view_judgment_seat(given):
        return None
    sit = given.get("situation") or {}
    f = ((sit.get("parts") or {}).get("edges") or {}).get("f_max10")
    n = sit.get("frames")
    out = {"f_max10": f, "gap": GAP, "clip_frames": n, "frames": [], "note": NOTE}
    if f is None:
        out["why"] = "최악 프레임 없음 — f_max10 이 None(0.10 넘게 늘어난 엣지가 없는 판정)"
    elif not isinstance(n, int) or n <= 0:
        out["why"] = "클립 프레임 수(situation.frames)가 없어 번호를 대지 않는다"
    else:
        out["frames"] = [x for x in (f - GAP, f, f + GAP) if 0 <= x < n]      # 클립 끝을 넘는 번호는 잘라 낸다
    mot = _motion_dir(given, data)
    blend = f"{mot}/animated.blend" if mot else None
    for view, sub, flag in VIEWS:
        if mot is None:
            out[view] = {"exists": False, "why": "재생 폴더를 정할 근거가 없다(판정 파일의 blend · given.inputs 의 재생 폴더 없음)"}
            continue
        rel = f"{mot}/{sub}/"
        v = {"root": "data", "dir": rel}
        if data is None:
            v.update(exists=None, why="데이터 뿌리가 없어 확인하지 못했다")
        elif not (Path(data) / rel).is_dir():
            v.update(exists=False, make=MAKE.format(blend=blend, out=rel, view=flag))
        else:
            d = Path(data) / rel
            pngs = sorted(p.name for p in d.glob("*.png"))
            v.update(exists=True, count=len(pngs))
            if out["frames"] and len(pngs) != n:
                v["why"] = f"프레임 수 불일치 — 재생 프레임 {len(pngs)}장 ≠ 클립 {n}프레임, 번호를 대지 않는다"
            elif out["frames"]:
                want = [f"{x:04d}.png" for x in out["frames"]]
                v["files"] = [w for w in want if (d / w).is_file()]
                miss = [w for w in want if w not in v["files"]]
                if miss:
                    v["missing"] = miss
            bf = Path(data) / blend
            if pngs and bf.is_file():
                v["stale"] = (d / pngs[0]).stat().st_mtime < bf.stat().st_mtime
                if v["stale"]:
                    v["stale_why"] = "재생 프레임이 animated.blend 보다 오래됐다 — 지금 판과 다를 수 있다"
        out[view] = v
    return out


def summary(vf):
    """터미널 한 줄."""
    if not vf:
        return None
    head = f"볼 프레임(사람용 — 모델은 보지 않음): f_max10 {vf['f_max10']}"
    if not vf["frames"]:
        return f"{head} — {vf.get('why', '번호 없음')}"
    parts = []
    for view, name in (("front", "정면"), ("side", "측면")):
        v = vf.get(view) or {}
        if v.get("files"):
            parts.append(f"{name} <data>/{v['dir']}{{{','.join(w[:-4] for w in v['files'])}}}.png"
                         + (" (blend 보다 오래됨)" if v.get("stale") else ""))
        elif v.get("exists") is False:
            parts.append(f"{name} 없음 — render_playback.py 로 만들 수 있다(결정 기록 view_frames.make)")
        else:
            parts.append(f"{name} {v.get('why') or '파일 없음'}")
    return f"{head} · 프레임 {vf['frames']} · " + " · ".join(parts)
