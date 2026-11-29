#!/usr/bin/env python3
"""인계 에이전트 관통용 시험 볼륨 — 재현 사례(2026-10-26 의 인계를 사본에서 되돌려 다시 풂) 준비.

  python3 tools/eval/prepare_agent_volume.py --src-data <데이터 미러> --out <새 폴더> \\
      --character lurker --clip-key idle --run run_lurker_idle_20261015_063849 [--dry-run]

원본(--src-data)은 읽기만 한다. 사본은 <out>/vol/data 에 만든다(<out> 은 없어야 하고 원본 밖이어야 한다). 복사하는 것:
  ① 완료 마커가 있는 단계의 선언 산출물 — scripts/orchestrate.py 의 stage_outputs(이어받을 때 오케스트레이터가 있는지 확인하는 것과
     같은 목록. 2026-11-29 준비 1번째 시도에서 02_sam2 를 빠뜨려 "마커는 있는데 산출물이 없다" 로 멈춘 뒤 손 목록 대신 이것을 쓴다)
  ② 다음에 돌 BAKE · G4 의 입력(stage_outputs 가 선언하지 않는다 — 손 목록): runs/<run>/ · 04_wham/<이름>_masked/ · 05_smpl_mesh/<이름>/ ·
     06_rig/<캐릭터>/*.json · 리그 폴더의 transferred.blend · rest_pose.json · *_params.json · motions/<이름>/ 의 wham_pose.npz · conv.log
복사하지 않는 것: 리그의 다른 blend · 이전 animated.blend · 다른 모션 폴더(_ga 판 포함).
사본의 역할표에서 그 클립 항목만 결정 당시 상태로 되돌린다 — source = source_prev(11/06 교체 전 판), bake.ground_align = false
(이 필드는 11/06 도입이라 10/26 에는 없었다 — PROJECT_STATUS 1029). 바꾼 전후와 모든 파일의 sha256 을 <out>/MANIFEST.txt 에.
개인 경로는 인자로만 받고 MANIFEST 에는 상대 경로만 쓴다.
"""
import argparse
import hashlib
import importlib
import json
import os
import shutil
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

TAG = "재현 사례(2026-10-26 의 인계를 사본에서 되돌려 다시 풂)"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def done_outputs(src, run, name, character, cfg):
    """완료 마커(runs/<run>/done/<단계>.done)마다 오케스트레이터의 stage_outputs — 원본 쪽 경로(디렉터리는 안의 파일 전부)."""
    old_vol = os.environ.get("PIPELINE_VOL")
    os.environ["PIPELINE_VOL"] = str(src.parent)              # data() = <src 의 부모>/data = src
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    try:
        import orchestrate
        o = importlib.reload(orchestrate)
        if o.data() != src:
            raise SystemExit(f"[오류] 데이터 뿌리는 <폴더>/data 여야 한다: {src}")
        c = {"track": "motion", "name": name, "character": character, "rig_dir": cfg["rig_dir"]}
        out = []
        for m in sorted((src / "runs" / run / "done").glob("*.done")):
            key = m.name[:-5]
            if key in o.MOTION_ONLY:                            # BAKE 이후는 이 사본에서 다시 돈다 — 복사하지 않는다
                continue
            for p in o.stage_outputs(key, name, c):
                p = Path(p)
                out += [q for q in p.rglob("*") if q.is_file()] if p.is_dir() else [p]
        return out
    finally:
        if old_vol is None:
            os.environ.pop("PIPELINE_VOL", None)
        else:
            os.environ["PIPELINE_VOL"] = old_vol


def plan(src, character, clip_key, run):
    meta = json.loads((src / "runs" / run / "run.json").read_text())
    name = meta["name"]
    cfg = json.loads((src / "06_rig" / character / "character.json").read_text())
    rig = cfg["rig_dir"]
    files = [p for p in (src / "runs" / run).rglob("*") if p.is_file()]
    files += [p for p in (src / "04_wham" / f"{name}_masked").rglob("*") if p.is_file()]
    files += [p for p in (src / "05_smpl_mesh" / name).rglob("*") if p.is_file()]
    files += sorted((src / "06_rig" / character).glob("*.json"))
    r = src / rig
    files += [r / cfg.get("blend", "transferred.blend"), r / cfg.get("rest_pose", "rest_pose.json")]
    files += sorted(r.glob("*_params.json"))
    files += [p for p in (r / "motions" / name / "wham_pose.npz", r / "motions" / name / "conv.log") if p.exists()]
    files += done_outputs(src, run, name, character, cfg)
    missing = [p for p in files if not p.exists()]
    if missing:
        raise SystemExit(f"[오류] 원본에 없다: {[str(p.relative_to(src)) for p in missing]}")
    return name, sorted(set(files))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src-data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--character", required=True)
    ap.add_argument("--clip-key", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    src, out = Path(a.src_data).expanduser().resolve(), Path(a.out).expanduser().resolve()
    if out.exists():
        raise SystemExit(f"[오류] 출력 폴더가 이미 있다 — 새 이름을 준다: {out.name}")
    if src == out or src in out.parents or out in src.parents:
        raise SystemExit("[오류] 사본은 원본 밖에 둔다")
    roles_p = src / "06_rig" / a.character / "clip_roles.json"
    entry = json.loads(roles_p.read_text())["clips"].get(a.clip_key)
    name, files = plan(src, a.character, a.clip_key, a.run)
    if entry is None or entry.get("source_prev") != name:
        raise SystemExit(f"[오류] 역할표 {a.clip_key} 의 source_prev 가 이 run 의 이름({name})이 아니다 — 되돌릴 근거가 없다")
    size = sum(p.stat().st_size for p in files)
    print(f"{TAG}\n  원본 {len(files)}개 · {size / 1e6:.1f} MB → {out}/vol/data")
    for p in files:
        print(f"    {p.relative_to(src)}  {p.stat().st_size:,} B")
    new_entry = {k: v for k, v in entry.items() if k not in ("source_prev", "accepted")}
    new_entry["source"] = name
    new_entry["bake"] = {**(entry.get("bake") or {}), "ground_align": False}
    print(f"  사본 역할표 {a.clip_key}: {json.dumps(entry, ensure_ascii=False)} → {json.dumps(new_entry, ensure_ascii=False)}")
    if a.dry_run:
        print("  (dry-run) 아무것도 만들지 않았다")
        return 0
    dst = out / "vol" / "data"
    rows = []
    for p in files:
        q = dst / p.relative_to(src)
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)
        if sha(p) != sha(q):
            raise SystemExit(f"[오류] 복사 대조 실패: {p.relative_to(src)}")
        rows.append(f"{sha(q)}  {p.relative_to(src)}")
    rq = dst / "06_rig" / a.character / "clip_roles.json"
    before = sha(rq)
    roles = json.loads(rq.read_text())
    roles["clips"][a.clip_key] = new_entry
    rq.write_text(json.dumps(roles, indent=1, ensure_ascii=False))
    (dst / "runs").mkdir(exist_ok=True)
    man = [f"# {TAG}", f"# 원본: --src-data 의 상대 경로 그대로 (원본은 읽기만). 캐릭터 {a.character} · 클립 {a.clip_key} · run {a.run}",
           f"# 사본 역할표 변경 — 06_rig/{a.character}/clip_roles.json 의 {a.clip_key} 항목만:",
           f"#   전 {json.dumps(entry, ensure_ascii=False)}", f"#   후 {json.dumps(new_entry, ensure_ascii=False)}",
           f"#   sha256 전 {before} · 후 {sha(rq)}", "# 복사한 파일 sha256 (복사 직후, 원본과 대조 일치):"] + rows
    (out / "MANIFEST.txt").write_text("\n".join(man) + "\n")
    print(f"  만들었다 — {out}/MANIFEST.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
