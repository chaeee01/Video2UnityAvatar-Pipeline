#!/usr/bin/env python3
"""역할표 옵션 도구(tools/review/set_clip_option.py) 시험 — 바꿀 수 있는 키 두 개 · 백업 · --dry-run · 사유 · 거부.

  python3 tests/test_set_clip_option.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "review" / "set_clip_option.py"
OK = True

ROLES = {"version": 1, "character": "chr", "note": "시험",
         "clips": {"idle": {"source": "chr_idle", "bake": {"ground_align": False}},
                   "run": {"source": "chr_run_01", "role": "move",
                           "accepted": [{"gate": "sweep", "reason": "r", "date": "2026-11-02", "metrics": {"sweep_worst": -0.3}}]}}}


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:300] if got != '' else ''}")


def run(rp, *args):
    p = subprocess.run([sys.executable, str(TOOL), "--roles", str(rp), *args], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def fresh(d):
    rp = Path(d) / "clip_roles.json"
    rp.write_text(json.dumps(ROLES, indent=1, ensure_ascii=False))
    return rp


def baks(rp):
    return sorted(rp.parent.glob(rp.name + ".bak_*"))


def main():
    print("1. 바꾸기 · 백업")
    with tempfile.TemporaryDirectory() as d:
        rp = fresh(d)
        before = rp.read_bytes()
        rc, out = run(rp, "--clip", "idle", "--set", "bake.ground_align=true", "--reason", "G4 바닥 CHECK — 바닥 정렬로 다시 굽는다")
        now = json.loads(rp.read_text())
        check("종료 코드 0", rc == 0, out)
        check("bake.ground_align false → true", now["clips"]["idle"]["bake"]["ground_align"] is True, now["clips"]["idle"])
        check("다른 항목 · 칸은 그대로", now["clips"]["run"] == ROLES["clips"]["run"] and now["note"] == ROLES["note"])
        b = baks(rp)
        check("백업 1개 · 내용 = 바꾸기 전", len(b) == 1 and b[0].read_bytes() == before, b)
        check("출력에 전 · 후 값과 백업 이름", "false" in out and "true" in out and b[0].name in out, out)
        rc, out = run(rp, "--clip", "chr_run_01", "--set", "role=inplace", "--reason", "제자리 연출용")
        now = json.loads(rp.read_text())
        check("source 이름으로도 찾는다 · role move → inplace", rc == 0 and now["clips"]["run"]["role"] == "inplace", out)
        check("같은 초 두 번 기록 — 백업 2개(덮이지 않는다)", len(baks(rp)) == 2, baks(rp))
        rc, out = run(rp, "--clip", "idle", "--set", "role=move", "--reason", "역할 제안 승인")
        check("역할이 없던 항목에 role 을 넣는다", rc == 0 and json.loads(rp.read_text())["clips"]["idle"]["role"] == "move", out)

    print("2. --dry-run")
    with tempfile.TemporaryDirectory() as d:
        rp = fresh(d)
        before = rp.read_bytes()
        rc, out = run(rp, "--clip", "idle", "--set", "bake.ground_align=true", "--reason", "r", "--dry-run")
        check("종료 코드 0 · 파일 불변 · 백업 없음", rc == 0 and rp.read_bytes() == before and not baks(rp), out)
        check("만들 백업 이름을 보여 준다", "bak_" in out and "dry-run" in out, out)

    print("3. 거부 (파일 불변)")
    bad = [
        (["--clip", "idle", "--set", "source=x", "--reason", "r"], "허용 키 밖 — source"),
        (["--clip", "idle", "--set", "bake.fallback_height=1.7", "--reason", "r"], "허용 키 밖 — bake 의 다른 키"),
        (["--clip", "run", "--set", "accepted=[]", "--reason", "r"], "허용 키 밖 — accepted"),
        (["--clip", "idle", "--set", "role=walk", "--reason", "r"], "role 값이 move · inplace 밖"),
        (["--clip", "idle", "--set", "bake.ground_align=yes", "--reason", "r"], "ground_align 값이 true · false 밖"),
        (["--clip", "idle", "--set", "bake.ground_align=false", "--reason", "r"], "이미 그 값 — 바꿀 것이 없다"),
        (["--clip", "nope", "--set", "role=move", "--reason", "r"], "역할표에 없는 클립"),
        (["--clip", "idle", "--set", "role=move", "--reason", ""], "빈 사유"),
        (["--clip", "idle", "--set", "role=move", "--reason", "줄\n바꿈"], "사유에 줄바꿈"),
        (["--clip", "idle", "--set", "role=move", "--reason", "x" * 301], "사유 300자 초과"),
        (["--clip", "idle", "--set", "role", "--reason", "r"], "키=값 형식이 아님"),
    ]
    for args, label in bad:
        with tempfile.TemporaryDirectory() as d:
            rp = fresh(d)
            before = rp.read_bytes()
            rc, out = run(rp, *args)
            check(f"거부: {label}", rc != 0 and rp.read_bytes() == before and not baks(rp), (rc, out))
    with tempfile.TemporaryDirectory() as d:
        rp = Path(d) / "clip_roles.json"
        rp.write_text("{깨진 json")
        rc, out = run(rp, "--clip", "idle", "--set", "role=move", "--reason", "r")
        check("거부: 역할표가 JSON 이 아님", rc != 0 and rp.read_text() == "{깨진 json", out)

    print("\n" + ("✅ 전체 통과" if OK else "❌ 실패 있음"))
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
