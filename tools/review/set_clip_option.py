#!/usr/bin/env python3
"""역할표 옵션 변경 — clip_roles.json 의 한 클립에서 허용된 두 키만 백업과 함께 바꾼다 (accept_clip.py 와 같은 관례).

  python3 tools/review/set_clip_option.py --roles <데이터>/06_rig/<캐릭터>/clip_roles.json \\
      --clip <납품 이름 또는 source> --set bake.ground_align=true|false --reason "<사유>" [--dry-run]
  python3 tools/review/set_clip_option.py ... --set role=move|inplace ...

바꿀 수 있는 키는 둘뿐이다 — `bake.ground_align`(true · false, 다시 굽기 전 · RUNBOOK 5.8 바닥 행) ·
`role`(move · inplace, RUNBOOK 5.8 발 쓸기 행 · HANDOFF_DECISIONS 12절 기준 8). 그 밖의 키(source · 수용 기록 · bake 의 다른 키)는 거부한다.
역할표는 채택 리그의 납품 설정이다 — 인계 에이전트 1단계는 시험 볼륨 사본에서만 이 명령을 실행한다(docs/HANDOFF_AGENT.md).

멈추는 경우: 역할표가 JSON 이 아님, 클립이 없음, 허용 키 밖, 값이 허용 값 밖, 이미 그 값(바꿀 것이 없다),
사유가 비었거나 줄바꿈 · 300자 초과. 쓰기 전에 역할표를 clip_roles.json.bak_<일시 마이크로초> 로 복사한다
(accept_clip.py 의 초 단위 백업은 같은 초 두 번 기록 시 첫 백업이 덮인다 — PROJECT_STATUS 11/23 발견 ③).
수용 기록은 이 명령으로 쓰지 않는다 — accept_clip.py 가 유일한 경로다.
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from g4_rules import resolve  # noqa: E402

ALLOWED = {"bake.ground_align": {"true": True, "false": False}, "role": {"move": "move", "inplace": "inplace"}}
REASON_MAX = 300


def parse_set(text):
    if "=" not in text:
        raise SystemExit(f"[오류] --set 은 키=값 이다: {text!r}")
    k, v = text.split("=", 1)
    if k not in ALLOWED:
        raise SystemExit(f"[오류] 바꿀 수 없는 키: {k!r} — 허용: {sorted(ALLOWED)}")
    if v not in ALLOWED[k]:
        raise SystemExit(f"[오류] {k} 의 값은 {sorted(ALLOWED[k])} 중 하나다: {v!r}")
    return k, ALLOWED[k][v]


def check_reason(r):
    if not r or not r.strip():
        raise SystemExit("[오류] --reason 이 비었다")
    if any(c in r for c in "\n\r\t\x00"):
        raise SystemExit("[오류] --reason 에 줄바꿈 · 제어 문자를 넣지 않는다")
    if len(r) > REASON_MAX:
        raise SystemExit(f"[오류] --reason 이 {REASON_MAX}자를 넘는다 ({len(r)}자)")


def get(entry, key):
    if key == "role":
        return entry.get("role")
    return (entry.get("bake") or {}).get("ground_align")


def put(entry, key, value):
    if key == "role":
        entry["role"] = value
    else:
        entry.setdefault("bake", {})["ground_align"] = value


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--roles", required=True)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--set", dest="set_", required=True, help="bake.ground_align=true|false 또는 role=move|inplace")
    ap.add_argument("--reason", required=True)
    ap.add_argument("--dry-run", action="store_true", help="바꿀 내용 · 만들 백업 이름만 보여 준다")
    a = ap.parse_args()
    key, value = parse_set(a.set_)
    check_reason(a.reason)
    rp = Path(a.roles)
    try:
        roles = json.loads(rp.read_text())
    except (OSError, ValueError) as e:
        raise SystemExit(f"[오류] 역할표를 읽지 못했다: {rp} ({type(e).__name__})")
    ck, entry = resolve(roles, a.clip)
    if ck not in roles.get("clips", {}):
        raise SystemExit(f"[오류] 역할표에 클립이 없다: {a.clip}")
    old = get(entry, key)
    if old == value:
        raise SystemExit(f"[오류] {ck} 의 {key} 는 이미 {json.dumps(value)} 다 — 바꿀 것이 없다")
    bak = rp.with_name(f"{rp.name}.bak_{datetime.now():%Y%m%d_%H%M%S_%f}")
    print(f"{ck} ({entry.get('source')}) {key}: {json.dumps(old)} → {json.dumps(value)}  사유: {a.reason}")
    if a.dry_run:
        print(f"  (dry-run) 쓰지 않았다. 실행하면 백업: {bak.name}")
        return 0
    new = json.loads(json.dumps(roles))
    put(new["clips"][ck], key, value)
    text = json.dumps(new, indent=1, ensure_ascii=False)
    if json.loads(text) != new:                      # 왕복 확인 — 쓰기 전에
        raise SystemExit("[오류] JSON 왕복이 맞지 않는다 — 쓰지 않았다")
    shutil.copy2(rp, bak)
    rp.write_text(text)
    print(f"  기록함: {rp.name}  (이전 판 {bak.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
