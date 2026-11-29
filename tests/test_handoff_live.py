#!/usr/bin/env python3
"""인계 처리 에이전트 0단계 — 맥 미러의 실제 run 으로 만든 live 상황 묶음이 평가 세트의 given 과 같은가 (S5).

  python3 tests/test_handoff_live.py          # 미러 ~/data 필요 (CI 는 SKIP)

situation 은 같아야 한다(코드 공유). date · character · inputs 는 뜻이나 출처가 달라 다를 수 있다 — 비교 표만 출력한다
(tools/eval/compare_handoff_live.py 와 같은 비교). 미러가 없으면 실패로 끝난다(조용히 0 으로 끝내지 않는다).
"""
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
from eval import compare_handoff_live as C      # noqa: E402

DATA = Path(os.environ.get("HANDOFF_DATA_ROOT", os.path.expanduser("~/data")))


def main():
    if not (DATA / "runs").is_dir():
        print(f"❌ 미러가 없다: {DATA}/runs — 이 시험은 맥에서 돈다(CI 는 SKIP)")
        return 1
    rows = C.compare(REPO / "eval" / "handoff" / "cases", DATA)
    ok = True
    for r in rows:
        same = r["fields"]["situation"] == "일치"
        ok &= same
        print(f"   {'✅' if same else '❌'} {r['id']}  situation {r['fields']['situation']}  "
              + "  ".join(f"{k} {v}" for k, v in r["fields"].items() if k != "situation"))
    ok &= len(rows) == 6
    print(f"\n{'✅ 전체 통과' if ok else '❌ 실패 있음'} ({len(rows)}건 — 평가 세트 S5 6건이어야 한다)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
