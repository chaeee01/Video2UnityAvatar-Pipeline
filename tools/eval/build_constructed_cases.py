#!/usr/bin/env python3
"""만든 사례(eval/handoff/constructed/) — 실제 사례에서 칸 하나만 바꾸고, 두 쪽 모두 기준 문서가 정답을 정하는 쌍만 만든다.

  python3 tools/eval/build_constructed_cases.py [--cases eval/handoff/cases] [--out eval/handoff/constructed]

입력은 평가 세트 사례 파일뿐이다(원본 데이터 · 데이터 뿌리 불필요) — 같은 입력이면 같은 파일이 나온다. 수치는 지어내지 않는다:
바꾼 칸 외에는 원래 사례의 값 그대로이고, 원래 사례 · 바꾼 칸 · 근거 줄을 label.evidence 에 적는다. given 에는 표지가 없다(폴더로 구분).
채점은 회귀 세트와 따로 낸다(tools/eval/score_handoff.py).

지금 만드는 쌍 (0.5단계 조사 d, 2026-11-29) — 4건:
  실제: stalker 수용 2건(G4 늘어남 CHECK, 최다 본 쌍 L_Hip|L_Knee = 무릎, 리그 스무딩 없음) — 받아들인 선례 "stalker 기기 무릎"(RUNBOOK 1081)
  만든 쪽: 최다 본 쌍만 5-4b 단계의 쌍으로 — 가랑이 L_Hip|R_Hip(RUNBOOK 738) · 겨드랑이 L_Shoulder|Spine1(742), 개수는 원래 값
          → seam_smooth {stages: [그 단계]} (RUNBOOK 1081 "한 단계 더한다", 인계 규칙 edges-unsmoothed-seam)
"사람이 정답을 정해야 함" 쌍(이미 한 단계 · 5-4b 에 없는 부위 · 역할 비움 등)은 만들지 않는다 — 기준 질문 목록으로.
"""
import argparse
import copy
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASES = ["g4edges-stalker_fall_front_v2-20261026", "g4edges-stalker_get_up_c-20261026"]
SWAPS = [("crotch", "L_Hip|R_Hip", 738), ("armpit", "L_Shoulder|Spine1", 742)]
FROM_PAIR = "L_Hip|L_Knee"


def build(cases_dir):
    out = []
    for bid in BASES:
        base = json.loads((Path(cases_dir) / f"{bid}.json").read_text())
        assert base["label"]["action"] == {"type": "accept", "args": {"gate": "edges"}}, bid
        tp = base["given"]["situation"]["parts"]["edges"]["top_pairs"]
        assert max(tp, key=tp.get) == FROM_PAIR, (bid, tp)
        assert base["given"]["context"]["rig_repairs"]["seam_smooth"] == [], bid
        for stage, pair, line in SWAPS:
            assert pair not in tp, (bid, pair)
            c = copy.deepcopy(base)
            g = c["given"]
            clip_tag = bid.split("-")[1]
            g["id"] = f"cg4edges-{clip_tag}-{stage}-{bid.split('-')[-1]}"
            new_tp = {pair: tp[FROM_PAIR], **{k: v for k, v in tp.items() if k != FROM_PAIR}}
            g["situation"]["parts"]["edges"]["top_pairs"] = new_tp
            g["inputs"] = []                       # 만든 사례 — 실제 재생 프레임 · 판정 파일은 이 상황의 것이 아니다
            c["set"] = "constructed"
            c["label"] = {
                "delivered_as": None,
                "action": {"type": "seam_smooth", "args": {"stages": [stage]}},
                "acceptable": None,
                "reason": f"늘어남 최다 본 쌍이 5-4b {stage} 단계의 쌍({pair})이고 그 리그에 {stage} 스무딩이 없다 — 한 단계 더한다",
                "reason_missing": None,
                "decided_by": {"kind": "constructed"},
                "approval": None, "outcome": None,
                "rule_solvable": True, "rule_id": "edges-unsmoothed-seam",
                "evidence": [{"constructed_from": bid, "changed": f"given.situation.parts.edges.top_pairs — {FROM_PAIR} → {pair} (개수는 원래 값)",
                              "inputs": "비움 — 실제 입력은 원래 상황의 것"},
                             {"pair_of": bid, "its_action": "accept", "why": "받아들인 선례 stalker 기기 무릎 (RUNBOOK 1081 · 982)"},
                             {"doc": "docs/RUNBOOK.md", "line": 1081}, {"doc": "docs/RUNBOOK.md", "line": line}],
                "redactions": [],
                "decision_group": {"id": g["id"], "size": 1, "evidence": [], "note": "만든 사례 — 단독"},
                "context_after": None,
            }
            out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", default=str(REPO / "eval" / "handoff" / "cases"))
    ap.add_argument("--out", default=str(REPO / "eval" / "handoff" / "constructed"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.json"):
        f.unlink()
    for c in build(a.cases):
        (out / f"{c['given']['id']}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1) + "\n")
    print(len(list(out.glob("*.json"))), "constructed")


if __name__ == "__main__":
    main()
