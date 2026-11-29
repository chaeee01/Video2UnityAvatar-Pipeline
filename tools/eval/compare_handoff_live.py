#!/usr/bin/env python3
"""live 상황 묶음 대 평가 세트 — 맥 미러에 run 폴더가 남은 S5 사례로 given 을 필드마다 비교한다.

  python3 tools/eval/compare_handoff_live.py [--cases eval/handoff/cases] [--data-root ~/data]

situation 은 같아야 한다(같은 함수). date(평가 = 결정일 · live = 멈춘 시도의 at) · character(평가 = 손 지정 ·
live = run.json → 없으면 null) · inputs(original_video 경로 규칙 · exists 확인 시각)는 뜻이나 출처가 달라 다를 수 있다.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handoff.situation import build_given     # noqa: E402

FIELDS = ("situation", "handoff", "clip", "id", "date", "character", "inputs")


def _short(v):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 120 else s[:117] + "…"


def compare(cases_dir, data):
    rows = []
    for p in sorted(Path(cases_dir).glob("s5-*.json")):
        c = json.loads(p.read_text())
        g = c["given"]
        run = g["situation"]["source"]["path"].split("/")[1]
        live = [x for x in build_given(Path(data) / "runs" / run, data) if x["handoff"] == "S5"]
        f = {}
        if not live:
            rows.append({"id": g["id"], "run": run, "fields": {k: "live 없음" for k in FIELDS}})
            continue
        L = live[0]
        for k in FIELDS:
            a, b = g.get(k), L.get(k)
            if k == "inputs":
                a = [(x["kind"], x["path"], x["exists"]) for x in a]
                b = [(x["kind"], x["path"], x["exists"]) for x in b]
                diff = [f"{x} → {y}" for x, y in zip(a, b) if x != y] + (["개수 다름"] if len(a) != len(b) else [])
                f[k] = "일치" if not diff else "불일치: " + "; ".join(diff)
            else:
                f[k] = "일치" if a == b else f"불일치: 평가 {_short(a)} · live {_short(b)}"
        rows.append({"id": g["id"], "run": run, "fields": f})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    repo = Path(__file__).resolve().parents[2]
    ap.add_argument("--cases", default=str(repo / "eval" / "handoff" / "cases"))
    ap.add_argument("--data-root", default=os.path.expanduser("~/data"))
    a = ap.parse_args()
    for r in compare(a.cases, Path(os.path.expanduser(a.data_root))):
        print(r["id"])
        for k, v in r["fields"].items():
            print(f"   {k:10s} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
