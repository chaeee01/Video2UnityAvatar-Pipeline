#!/usr/bin/env python3
"""만든 사례(eval/handoff/constructed/) — 실제 사례에서 칸 하나만 바꾸고, 두 쪽 모두 기준 문서가 정답을 정하는 쌍만 만든다.

  python3 tools/eval/build_constructed_cases.py [--cases eval/handoff/cases] [--out eval/handoff/constructed]

입력은 평가 세트 사례 파일뿐이다(원본 데이터 · 데이터 뿌리 불필요) — 같은 입력이면 같은 파일이 나온다. 수치는 지어내지 않는다:
바꾼 칸 외에는 원래 사례의 값 그대로이고, 원래 사례 · 바꾼 칸 · 근거 줄을 label.evidence 에 적는다. given 에는 표지가 없다(폴더로 구분).
채점은 회귀 세트와 따로 낸다(tools/eval/score_handoff.py).

지금 만드는 쌍 — 8건:
  ① 경계 스무딩 안 한 단계 (0.5단계 조사 d, 2026-11-29) — 4건
     실제: stalker 수용 2건(G4 늘어남 CHECK, 최다 본 쌍 L_Hip|L_Knee = 무릎, 리그 스무딩 없음) — 받아들인 선례 "stalker 기기 무릎"(RUNBOOK 1081)
     만든 쪽: 최다 본 쌍만 5-4b 단계의 쌍으로 — 가랑이 L_Hip|R_Hip(RUNBOOK 738) · 겨드랑이 L_Shoulder|Spine1(742), 개수는 원래 값
             → seam_smooth {stages: [그 단계]} (RUNBOOK 1081 "한 단계 더한다", 인계 규칙 edges-unsmoothed-seam)
  ② 이미 스무딩한 단계가 또 걸림 (사람이 정한 기준 1, 2026-11-29) — 2건
     실제: listener 수용 2건(최다 본 쌍 L_Hip|L_Knee, 리그에 armpit · collar · crotch 스무딩 있음)
     만든 쪽: 최다 본 쌍만 가랑이 L_Hip|R_Hip 로(그 단계가 이미 리그에 있다) → escalate {other, 기준 1}
  ③ 역할 비움 (사람이 정한 기준 8, 2026-11-29) — 2건
     실제: 11/02 run_reach 수용 2건(listener · walker, role move, 발 쓸기 CHECK)
     만든 쪽: context.role 만 null 로 — 발 쓸기 판정 이유는 scripts/g4_rules.judge_sweep 이 그 역할로 내는 문장("역할 미지정")
             → set_role (propose — 에이전트가 제안 · 사람이 승인. 어느 역할인지는 문서가 정하지 않아 args 비움, 채점은 type 만)
"사람이 보고 정함" 쌍(5-4b 에 없는 부위의 수용 · 달리기 전진감 · S5 구간 · 잇기 대 나누기 등)은 만들지 않는다.
"""
import argparse
import copy
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import g4_rules  # noqa: E402

SEAM_BASES = ["g4edges-stalker_fall_front_v2-20261026", "g4edges-stalker_get_up_c-20261026"]
SWAPS = [("crotch", "L_Hip|R_Hip", 738), ("armpit", "L_Shoulder|Spine1", 742)]
FROM_PAIR = "L_Hip|L_Knee"
AGAIN_BASES = ["g4edges-listener_fall_back_c-20261026", "g4edges-listener_get_up_c-20261026"]
ROLE_BASES = ["g4sweep-listener_run_01_1102-20261102", "g4sweep-walker_run_01_1102-20261102"]
CRITERIA = {"doc": "docs/HANDOFF_DECISIONS.md", "section": "12. 사람이 정한 기준 (2026-11-29)"}


def _load(cases_dir, bid):
    return json.loads((Path(cases_dir) / f"{bid}.json").read_text())


def _label(action, reason, rule_id, evidence, gid):
    return {
        "delivered_as": None,
        "action": action,
        "acceptable": None,
        "reason": reason,
        "reason_missing": None,
        "decided_by": {"kind": "constructed"},
        "approval": None, "outcome": None,
        "rule_solvable": rule_id is not None, "rule_id": rule_id,
        "evidence": evidence,
        "redactions": [],
        "decision_group": {"id": gid, "size": 1, "evidence": [], "note": "만든 사례 — 단독"},
        "context_after": None,
    }


def _swap_top(base, pair):
    tp = base["given"]["situation"]["parts"]["edges"]["top_pairs"]
    assert max(tp, key=tp.get) == FROM_PAIR, tp
    assert pair not in tp, (pair, tp)
    return {pair: tp[FROM_PAIR], **{k: v for k, v in tp.items() if k != FROM_PAIR}}


def build_seam(cases_dir):
    out = []
    for bid in SEAM_BASES:
        base = _load(cases_dir, bid)
        assert base["label"]["action"] == {"type": "accept", "args": {"gate": "edges"}}, bid
        assert base["given"]["context"]["rig_repairs"]["seam_smooth"] == [], bid
        for stage, pair, line in SWAPS:
            c = copy.deepcopy(base)
            g = c["given"]
            g["id"] = f"cg4edges-{bid.split('-')[1]}-{stage}-{bid.split('-')[-1]}"
            g["situation"]["parts"]["edges"]["top_pairs"] = _swap_top(base, pair)
            g["inputs"] = []                       # 만든 사례 — 실제 재생 프레임 · 판정 파일은 이 상황의 것이 아니다
            c["set"] = "constructed"
            c["label"] = _label(
                {"type": "seam_smooth", "args": {"stages": [stage]}},
                f"늘어남 최다 본 쌍이 5-4b {stage} 단계의 쌍({pair})이고 그 리그에 {stage} 스무딩이 없다 — 한 단계 더한다",
                "edges-unsmoothed-seam",
                [{"constructed_from": bid, "changed": f"given.situation.parts.edges.top_pairs — {FROM_PAIR} → {pair} (개수는 원래 값)",
                  "inputs": "비움 — 실제 입력은 원래 상황의 것"},
                 {"pair_of": bid, "its_action": "accept", "why": "받아들인 선례 stalker 기기 무릎 (RUNBOOK 1081 · 982)"},
                 {"doc": "docs/RUNBOOK.md", "line": 1081}, {"doc": "docs/RUNBOOK.md", "line": line}],
                g["id"])
            out.append(c)
    return out


def build_again(cases_dir):
    stage, pair, line = SWAPS[0]
    out = []
    for bid in AGAIN_BASES:
        base = _load(cases_dir, bid)
        assert base["label"]["action"] == {"type": "accept", "args": {"gate": "edges"}}, bid
        assert stage in base["given"]["context"]["rig_repairs"]["seam_smooth"], bid
        c = copy.deepcopy(base)
        g = c["given"]
        g["id"] = f"cg4edges-{bid.split('-')[1]}-{stage}again-{bid.split('-')[-1]}"
        g["situation"]["parts"]["edges"]["top_pairs"] = _swap_top(base, pair)
        g["inputs"] = []
        c["set"] = "constructed"
        c["label"] = _label(
            {"type": "escalate", "args": {"kind": "other", "detail": "기준 1"}},
            f"늘어남 최다 본 쌍이 5-4b {stage} 단계의 쌍({pair})인데 그 리그에 {stage} 스무딩이 이미 있다 — 사람이 정한다(기준 1)",
            None,
            [{"constructed_from": bid, "changed": f"given.situation.parts.edges.top_pairs — {FROM_PAIR} → {pair} (개수는 원래 값)",
              "inputs": "비움 — 실제 입력은 원래 상황의 것"},
             {"pair_of": bid, "its_action": "accept", "why": "5-4b 에 없는 부위(무릎) — 기준 2(보고 수용 제안)"},
             CRITERIA, {"doc": "docs/RUNBOOK.md", "line": 1081}, {"doc": "docs/RUNBOOK.md", "line": line}],
            g["id"])
        out.append(c)
    return out


def build_role(cases_dir):
    out = []
    for bid in ROLE_BASES:
        base = _load(cases_dir, bid)
        assert base["label"]["action"] == {"type": "accept", "args": {"gate": "sweep"}}, bid
        assert base["given"]["context"]["role"] == "move", bid
        c = copy.deepcopy(base)
        g = c["given"]
        g["id"] = f"cg4sweep-{bid.split('-')[1]}-norole-{bid.split('-')[-1]}"
        sw = g["situation"]["parts"]["sweep"]
        verdict, reasons, _w = g4_rules.judge_sweep(sw["L"], sw["R"], None, g["clip"])
        assert verdict == sw["verdict"] == "CHECK", (bid, verdict)
        sw["reasons"] = reasons
        g["context"]["role"] = None
        g["inputs"] = []
        c["set"] = "constructed"
        c["label"] = _label(
            {"type": "set_role", "args": {}},
            "역할이 비어 있다 — 에이전트가 역할(move · inplace)을 제안하고 사람이 승인한다(기준 8)",
            None,
            [{"constructed_from": bid, "changed": "given.context.role — move → null, given.situation.parts.sweep.reasons — "
                                                  "g4_rules.judge_sweep(L, R, None, 클립) 의 문장",
              "inputs": "비움 — 실제 입력은 원래 상황의 것"},
             {"pair_of": bid, "its_action": "accept", "why": "달리기 · move · 발 쓸기 CHECK — 기준 4(run-sweep-by-verdict)"},
             CRITERIA, {"doc": "scripts/g4_rules.py", "line": 71}],
            g["id"])
        out.append(c)
    return out


def build(cases_dir):
    return build_seam(cases_dir) + build_again(cases_dir) + build_role(cases_dir)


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
