#!/usr/bin/env python3
"""비전 모델 판단 검증 실험 (2026-12-04) — 1단계: 후보 → 40건 → 구간 → mp4 45개 · 대응표 · 표시 화면.

  python3 tools/vlm_check/make_cases.py --out ~/data_verify_vlm_1204 \\
      --rig-root ~/data/06_rig --g4-root <G4 판정 · 덤프가 있는 폴더> --g4-root <다시 잰 판정 폴더> [--dry-run]

읽기만 하는 것: 리그 폴더의 _playback(재생 프레임) · animated.blend 시각, G4 판정 JSON(g4_*.json) · dump2 덤프(_dump/*.json).
쓰는 것: --out 아래만 — clips/<무작위 id>.mp4, key/(대응표 · 순서 · 후보 표 — 표시 화면은 읽지 않는다), index.html.
--out 아래에 파일이 하나라도 있으면 멈춘다(덮어쓰지 않는다). 게임팀 에셋 화면이라 --out 은 레포 밖이어야 한다.

한 건 = 최악 프레임(f_max10) ±12 의 25프레임(24fps, 약 1.04초), 0.10 초과가 0 이면 씨앗 고정 무작위 구간. 클립당 1건.
40건 = 0.10 초과 수 구간별 층 추출(0:12 · 1-50:4 · 51-150:9 · 151-300:7 · 301-600:5 · 601-:3), 리그 판 쌍은 반드시 포함.
표시 45번 = 40건 + 중복 5건(처음 본 것과 10번 이상 떨어뜨림).
"""
import argparse
import collections
import glob
import html
import json
import os
import random
import secrets
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import instruction  # noqa: E402

SEED = 1204
WIN_HALF, WIN = 12, 25
FPS = 24
BINS = [(0, 0, 12), (1, 50, 4), (51, 150, 9), (151, 300, 7), (301, 600, 5), (601, 10 ** 9, 3)]
N_DUP, DUP_GAP = 5, 10
# 리그 판 쌍(같은 동작, 다른 리그) — 수리 전후(listener_attack · listener_roar_02) · 리그 바뀜(나머지)
PAIRS = {
    "listener_attack": ["listener_apose_05", "listener_apose_06", "listener_apose_06_wfix"],
    "listener_roar_02": ["listener_apose_05", "listener_apose_06_wfix"],
    "listener_idle": ["listener_apose_05", "listener_apose_06"],
    "listener_walk_02": ["listener_apose_05", "listener_apose_06"],
    "walker_run_fwd": ["walker_walk_02", "walker_apose_05"],
}
PAIR_KIND = {"listener_attack": "수리 전후", "listener_roar_02": "수리 전후"}
MUST = {f"{rig}/motions/{clip}" for clip, rigs in PAIRS.items() for rig in rigs}


def mdir_of(b):
    if not b or "/06_rig/" not in b:
        return None
    rel = b.split("/06_rig/", 1)[1]
    return rel[:-len("/animated.blend")] if rel.endswith("/animated.blend") else rel.rstrip("/")


def collect(rig_root, g4_roots):
    src = collections.defaultdict(list)
    for root in g4_roots:
        for f in sorted(glob.glob(f"{root}/**/g4_*.json", recursive=True)):
            try:
                d = json.load(open(f))
            except (OSError, ValueError):
                continue
            m, e = mdir_of(d.get("blend") or d.get("anim")), d.get("edges") or {}
            if m and "max10" in e:
                src[m].append(dict(kind="g4", mt=os.path.getmtime(f), max10=e["max10"], longest=e.get("longest"),
                                   fm=e.get("f_max10"), top=e.get("top_pairs"), ev=e.get("verdict"), step=1))
        for f in sorted(glob.glob(f"{root}/**/_dump/*.json", recursive=True)):
            try:
                d = json.load(open(f))
            except (OSError, ValueError):
                continue
            m, L = mdir_of(d.get("blend")), d.get("long")
            if not m or not L:
                continue
            ks = sorted(L, key=int)
            fw = max(ks, key=lambda k: L[k][1])
            top = dict(sorted((L[fw][3] if len(L[fw]) > 3 else {}).items(), key=lambda t: -t[1])[:3])
            src[m].append(dict(kind="dump", mt=os.path.getmtime(f), max10=L[fw][1],
                               longest=round(max(v[2] for v in L.values()), 4), fm=int(fw) if L[fw][1] > 0 else None,
                               top=top, ev=None, step=int(ks[1]) - int(ks[0]) if len(ks) > 1 else 1))
    rows = []
    for m, ss in src.items():
        pb = Path(rig_root) / m / "_playback"
        if not pb.is_dir():
            continue
        pngs = sorted(pb.glob("*.png"))
        bl = Path(rig_root) / m / "animated.blend"
        blm = bl.stat().st_mtime if bl.exists() else None
        fresh = [s for s in ss if blm is None or s["mt"] >= blm]          # blend 보다 오래된 측정은 쓰지 않는다
        if not fresh or (pngs and blm and pngs[0].stat().st_mtime < blm):
            continue
        use = sorted(fresh, key=lambda s: (s["kind"] == "g4", s["mt"]))[-1]
        fm, fm_from = use["fm"], use["kind"]
        if fm is None and use["max10"] > 0:
            alt = sorted([s for s in fresh if s["fm"] is not None and s["max10"] == use["max10"]],
                         key=lambda s: (s["kind"] == "g4", s["mt"]))
            if alt:
                fm, fm_from = alt[-1]["fm"], alt[-1]["kind"]
        rows.append(dict(mdir=m, rig=m.split("/")[0], frames=len(pngs), max10=use["max10"], longest=use["longest"],
                         f_max10=fm, f_from=fm_from, src=use["kind"], step=use["step"], g4_edges=use["ev"],
                         top=list((use["top"] or {}).items())[:2]))
    rows.sort(key=lambda r: (r["max10"], r["longest"] or 0, r["mdir"]))
    return rows


def pick(rows):
    rnd = random.Random(SEED)
    out = []
    for lo, hi, q in BINS:
        xs = [r for r in rows if lo <= r["max10"] <= hi]
        must = [r for r in xs if r["mdir"] in MUST]
        rest = [r for r in xs if r["mdir"] not in MUST]
        if lo == 0:                                   # 대조군: 최장 길이를 고르게
            rest.sort(key=lambda r: (r["longest"], r["mdir"]))
            k = q - len(must)
            sel = must + [rest[round(i * (len(rest) - 1) / (k - 1))] for i in range(k)]
        else:
            rnd.shuffle(rest)
            rest.sort(key=lambda r: sum(1 for m in must if m["rig"] == r["rig"]))
            sel = (must + rest)[:q]
        out += sel
    for r in out:
        n, f = r["frames"], r["f_max10"]
        s = rnd.randrange(0, n - WIN + 1) if f is None else min(max(f - WIN_HALF, 0), n - WIN)
        r["window"] = [s, s + WIN - 1]
        r["window_kind"] = "무작위(0.10 초과 0)" if f is None else "f_max10 ±12"
        clip = r["mdir"].split("/")[-1]
        r["pair"] = clip if clip in PAIRS and r["rig"] in PAIRS[clip] else None
        r["pair_kind"] = (PAIR_KIND.get(clip, "리그 바뀜") if r["pair"] else None)
        r["g4_check"] = bool(r["max10"] > 10 or (r["longest"] or 0) > 0.11)   # scripts/g4_rules.py EDGE_MAX10 · LONGEST_MAX
    return out


def order(cases):
    rnd = random.Random(SEED + 1)
    ids = [c["id"] for c in cases]
    rnd.shuffle(ids)
    dups = rnd.sample(ids[:len(ids) - DUP_GAP - 1], N_DUP)     # 처음 본 뒤 10번 넘게 떨어질 자리가 있는 건에서만
    seq = [(i, False) for i in ids]
    for d in dups:
        first = next(k for k, (i, _) in enumerate(seq) if i == d)
        lo = first + DUP_GAP + 1
        spots = [p for p in range(lo, len(seq) + 1)
                 if (p == 0 or seq[p - 1][0] != d) and (p >= len(seq) or seq[p][0] != d)]
        seq.insert(rnd.choice(spots), (d, True))
    return seq, dups


def encode(rig_root, case, out_mp4):
    s = case["window"][0]
    src = Path(rig_root) / case["mdir"] / "_playback" / "%04d.png"
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-framerate", str(FPS), "-start_number", str(s), "-i", str(src),
           "-frames:v", str(WIN), "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
           "-r", str(FPS), "-fps_mode", "cfr", "-map_metadata", "-1", "-metadata", "title=", "-movflags", "+faststart",
           str(out_mp4)]
    subprocess.run(cmd, check=True)
    p = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_frames,width,height,r_frame_rate", "-of", "json", str(out_mp4)],
                       capture_output=True, text=True, check=True)
    st = json.loads(p.stdout)["streams"][0]
    return dict(frames=int(st["nb_read_frames"]), w=st["width"], h=st["height"], rate=st["r_frame_rate"])


START_NOTES_1 = ('    <p class="sub">모두 45번이고 10~15분쯤 걸립니다. 답은 이 브라우저에 중간 저장되어, 창을 닫았다가 다시 열면 이어서 할 수 있습니다.</p>\n'
                 '    <p class="sub"><b>먼저 전체 화면으로 바꾼 뒤 시작하세요.</b> 시작할 때의 창 크기로 표시 크기를 정하고 끝까지 고정합니다'
                 '(최대 540×960, 줄이기만 하고 늘리지 않음). 도중에 창 크기를 바꾸면 원래 크기로 되돌려야 이어집니다.</p>\n')


def write_page(out, ids, made, start_notes=START_NOTES_1, store="vlm_check_1204_state", filename="vlm_labels_1204.json",
               target=None):
    """표시 화면을 쓴다. 기본값은 1차(2026-12-04) 화면과 글자까지 같다."""
    tpl = (Path(__file__).resolve().parent / "page.html").read_text()
    page = (tpl.replace("__START_NOTES__", start_notes).replace("__STORE__", store).replace("__FILENAME__", filename)
               .replace("__TARGET__", json.dumps(target))
               .replace("__TRIALS__", json.dumps(ids))
               .replace("__INSTRUCTION__", html.escape(instruction.HUMAN))
               .replace("__INSTRUCTION_JSON__", json.dumps(instruction.HUMAN, ensure_ascii=False))
               .replace("__MADE__", made))
    (out / "index.html").write_text(page)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--rig-root", required=True)
    ap.add_argument("--g4-root", action="append", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--page-only", action="store_true", help="key/order.json 으로 index.html 만 다시 쓴다(mp4 · 대응표는 그대로)")
    a = ap.parse_args()
    out, rig_root = Path(os.path.expanduser(a.out)), os.path.expanduser(a.rig_root)
    repo = Path(__file__).resolve().parents[2]
    if out.resolve().is_relative_to(repo):
        raise SystemExit("[오류] --out 은 레포 밖이어야 한다(게임팀 에셋 화면)")
    if a.page_only:
        o = json.loads((out / "key" / "order.json").read_text())
        write_page(out, [t["id"] for t in o["trials"]], o["made"])
        print(f"index.html 다시 씀 — 표시 {len(o['trials'])}번")
        return 0
    rows = collect(rig_root, [os.path.expanduser(g) for g in a.g4_root])
    cases = pick(rows)
    print(f"후보 {len(rows)} · 고름 {len(cases)} · G4 CHECK {sum(c['g4_check'] for c in cases)}")
    if a.dry_run:
        for c in cases:
            print(f"  {c['max10']:5} {c['longest']:.3f} f={c['f_max10']} win={c['window']} {c['src']} {c['mdir']}")
        return 0
    if out.exists() and any(p.is_file() for p in out.rglob("*")):
        raise SystemExit(f"[오류] 이미 파일이 있다 — 덮어쓰지 않는다: {out}")
    for c in cases:
        c["id"] = secrets.token_hex(4)
    seq, dups = order(cases)
    for sub in ("clips", "key", "labels", "model"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    for c in cases:
        c["mp4"] = encode(rig_root, c, out / "clips" / f"{c['id']}.mp4")
        if c["mp4"]["frames"] != WIN:
            raise SystemExit(f"[오류] 프레임 수 {c['mp4']['frames']} ≠ {WIN}: {c['id']}")
    made = datetime.now().isoformat(timespec="seconds")
    (out / "key" / "key.json").write_text(json.dumps(
        {"made": made, "seed": SEED, "window": WIN, "fps": FPS, "bins": BINS, "cases": cases}, ensure_ascii=False, indent=1))
    (out / "key" / "order.json").write_text(json.dumps(
        {"made": made, "trials": [{"no": k + 1, "id": i, "dup": d} for k, (i, d) in enumerate(seq)], "dups": dups},
        ensure_ascii=False, indent=1))
    (out / "key" / "candidates.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0))
    write_page(out, [i for i, _ in seq], made)
    print(f"mp4 {len(cases)}개 (모두 {WIN}프레임 · {FPS}fps) · 표시 {len(seq)}번 (중복 {len(dups)}) → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
