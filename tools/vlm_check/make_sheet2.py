#!/usr/bin/env python3
"""비전 모델 판단 검증 2차 (2026-12-04_b) — 새 시험지: 1차에 쓰지 않은 재생 프레임 클립 전부 → mp4 · 대응표 · 표시 화면.

  python3 tools/vlm_check/make_sheet2.py --out ~/data_verify_vlm_1204/sheet2 --first ~/data_verify_vlm_1204 \\
      --rig-root ~/data/06_rig --g4-root <G4 판정 · 덤프 폴더> --g4-root <다시 잰 판정 폴더> [--dry-run]

후보 = 리그 폴더의 정면 재생 프레임(_playback) 전부 − 1차 40건. 뺀다: 25장 미만 · 번호가 0000 부터 이어지지 않음 · 540×960 아님 ·
수치가 있는데 장수가 판정의 프레임 수와 다름. 수치(0.10 초과 수 · 최장 · f_max10)는 make_cases.collect 와 같은 규칙으로 붙인다(없으면 '수치 없음').
구간 = f_max10 ±12(25프레임). f_max10 이 없으면(0.10 초과 0, 또는 수치 없음) 씨앗 고정 무작위 25프레임.
표시 = 전체 + 중복 약 10%(처음 본 것과 10번 이상 떨어뜨림). 쓰는 곳은 --out 아래만, 파일이 하나라도 있으면 멈춘다.
"""
import argparse
import collections
import json
import os
import random
import secrets
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_cases as M  # noqa: E402

SEED = 12043
DUP_RATE, DUP_GAP = 0.10, 10
SIZE = (540, 960)
START_NOTES = ('    <p class="sub">모두 __N__번이고 15~20분쯤 걸립니다. 답은 이 브라우저에 중간 저장되어, 창을 닫았다가 다시 열면 이어서 할 수 있습니다.</p>\n'
               '    <p class="sub"><b>1차와 같은 크기로 보이게 해 주세요.</b> 1차는 브라우저 창 1512×828(전체 화면 아님)에서 표시 447×796 이었습니다. '
               '1차 때처럼 창을 최대화(전체 화면 아님)한 뒤, 아래 "지금 창 … → 표시 크기" 가 447×796 인지 보고 시작하세요. '
               '시작할 때의 크기를 끝까지 고정하고, 도중에 창 크기를 바꾸면 원래 크기로 되돌려야 이어집니다.</p>\n')
TARGET = {"css_w": 447, "css_h": 796, "win_w": 1512, "win_h": 828}


def pool(rig_root, g4_roots, used):
    rows = {r["mdir"]: r for r in M.collect(rig_root, g4_roots)}
    out, dropped = [], collections.Counter()
    for pb in sorted(Path(rig_root).glob("**/_playback")):
        m = str(pb.parent.relative_to(rig_root))
        if m in used:
            dropped["1차 40건"] += 1
            continue
        names = sorted(p.name for p in pb.glob("*.png"))
        n = len(names)
        if n < M.WIN:
            dropped["25장 미만"] += 1
            continue
        if names != [f"{i:04d}.png" for i in range(n)]:
            dropped["번호가 0000 부터 이어지지 않음"] += 1
            continue
        try:
            sz = Image.open(pb / names[0]).size
            Image.open(pb / names[-1]).verify()
        except OSError:
            dropped["열 수 없음"] += 1
            continue
        if sz != SIZE:
            dropped[f"크기 {sz[0]}×{sz[1]}"] += 1
            continue
        r = rows.get(m)
        if r and r["frames"] != n:
            dropped["프레임 수 불일치"] += 1
            continue
        c = {"mdir": m, "rig": m.split("/")[0], "frames": n, "has_metric": r is not None,
             "clip": m.split("/")[-1] if "/motions/" in m else m}
        c["char"] = c["rig"].split("_")[0]
        if r:
            c.update({k: r[k] for k in ("max10", "longest", "f_max10", "f_from", "src", "step", "g4_edges", "top")})
            c["g4_check"] = bool(r["max10"] > 10 or (r["longest"] or 0) > 0.11)
        out.append(c)
    return out, dropped


def windows(cases):
    rnd = random.Random(SEED)
    for c in cases:
        n, f = c["frames"], c.get("f_max10")
        if f is None:
            s = rnd.randrange(0, n - M.WIN + 1)
            c["window_kind"] = "무작위(수치 없음)" if not c["has_metric"] else "무작위(0.10 초과 0)"
        else:
            s = min(max(f - M.WIN_HALF, 0), n - M.WIN)
            c["window_kind"] = "f_max10 ±12"
        c["window"] = [s, s + M.WIN - 1]


def order(ids):
    rnd = random.Random(SEED + 1)
    ids = ids[:]
    rnd.shuffle(ids)
    n_dup = round(len(ids) * DUP_RATE)
    dups = rnd.sample(ids[:len(ids) - DUP_GAP - 1], n_dup)
    seq = [(i, False) for i in ids]
    for d in dups:
        first = next(k for k, (i, _) in enumerate(seq) if i == d)
        spots = [p for p in range(first + DUP_GAP + 1, len(seq) + 1)
                 if seq[p - 1][0] != d and (p >= len(seq) or seq[p][0] != d)]
        seq.insert(rnd.choice(spots), (d, True))
    return seq, dups


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--first", required=True, help="1차 폴더(key/key.json 으로 1차 40건을 뺀다)")
    ap.add_argument("--rig-root", required=True)
    ap.add_argument("--g4-root", action="append", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    out, first, rig_root = (Path(os.path.expanduser(x)) for x in (a.out, a.first, a.rig_root))
    if out.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit("[오류] --out 은 레포 밖이어야 한다(게임팀 에셋 화면)")
    used = {c["mdir"] for c in json.loads((first / "key" / "key.json").read_text())["cases"]}
    cases, dropped = pool(rig_root, [os.path.expanduser(g) for g in a.g4_root], used)
    windows(cases)
    nm = sum(c["has_metric"] for c in cases)
    print(f"후보 {len(cases)}건 (수치 있음 {nm} · 없음 {len(cases) - nm}) · 뺀 것 {dict(dropped)}")
    print("리그별", dict(collections.Counter(c["rig"] for c in cases)))
    if a.dry_run:
        return 0
    if out.exists() and any(p.is_file() for p in out.rglob("*")):
        raise SystemExit(f"[오류] 이미 파일이 있다 — 덮어쓰지 않는다: {out}")
    for c in cases:
        c["id"] = secrets.token_hex(4)
    seq, dups = order([c["id"] for c in cases])
    for sub in ("clips", "key", "labels"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    for c in cases:
        c["mp4"] = M.encode(rig_root, c, out / "clips" / f"{c['id']}.mp4")
        if c["mp4"]["frames"] != M.WIN:
            raise SystemExit(f"[오류] 프레임 수 {c['mp4']['frames']} ≠ {M.WIN}: {c['id']}")
    made = datetime.now().isoformat(timespec="seconds")
    (out / "key" / "key.json").write_text(json.dumps(
        {"made": made, "seed": SEED, "window": M.WIN, "fps": M.FPS, "dropped": dict(dropped), "cases": cases},
        ensure_ascii=False, indent=1))
    (out / "key" / "order.json").write_text(json.dumps(
        {"made": made, "trials": [{"no": k + 1, "id": i, "dup": d} for k, (i, d) in enumerate(seq)], "dups": dups},
        ensure_ascii=False, indent=1))
    M.write_page(out, [i for i, _ in seq], made, start_notes=START_NOTES.replace("__N__", str(len(seq))),
                 store="vlm_check_1204_sheet2_state", filename="vlm_labels_1204_sheet2.json", target=TARGET)
    print(f"mp4 {len(cases)}개 · 표시 {len(seq)}번 (중복 {len(dups)}) → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
