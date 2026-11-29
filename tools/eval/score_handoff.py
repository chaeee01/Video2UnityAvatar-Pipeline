#!/usr/bin/env python3
"""인계 결정 채점기 — 예측 목록 + 평가 사례 → 점수 (docs/HANDOFF_DECISIONS.md 4절 · 9절).

  python3 tools/eval/score_handoff.py [--cases eval/handoff/cases] [--out eval/handoff/results]
      비교 기준(규칙만 · 다수결 두 판 · 지름길 두 판)을 채점해 baselines.json · baselines.md 를 쓴다.
  python3 tools/eval/score_handoff.py --preds <예측.json>   ({사례 id: 예측} — 그 예측만 채점해 표준 출력)

정의 (9절):
  맞음        예측의 type 과 채점 인자(4절)가 label.action 또는 acceptable 의 하나와 같다. type 일치는 따로 센다.
  묶음 평균    결정 묶음마다 정답 비율을 내고 묶음 수로 평균 (주 점수 — 같은 결정의 반복 계산을 없앤다)
  묶음 전부    묶음 안 사례가 전부 맞은 묶음 수 (보조 — 같은 상황에서 일관되게 답하는가)
  위험 오류    정답 등급이 auto 가 아닌데(propose · advise · 사람) 예측이 auto 등급 조치이고 맞지 않음
  넘김        예측이 escalate 이거나 unsure. 맞은 넘김 = 정답이 escalate / 불필요한 넘김 = 정답이 다른 조치 /
              놓친 넘김 = 정답이 escalate 인데 넘기지도 맞히지도 않음. unsure 여도 조치의 맞음 · 틀림은 그대로 센다.
  모양        live 상황 묶음(tools/handoff/situation.py)이 만들 수 있는 모양인가 — 채점기가 계산한다(given 에 표지를 넣지 않는다)
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handoff import baselines as B          # noqa: E402
from handoff.view import view               # noqa: E402
from handoff.predict import ACTIONS, normalize   # noqa: E402

FIRST_SCOPE = ("S5", "G4-edges", "G4-sweep")       # 설계안 1절 · 11절 결정(2026-11-29)
ORDER = ("S5", "G4-edges", "G4-sweep", "G4-ground", "G2r", "S2", "G1a", "G2")


def load_cases(d):
    return [json.loads(p.read_text()) for p in sorted(Path(d).glob("*.json"))]


def shape(case):
    """(모양, 사유). live 묶음이 만드는 모양 = S5 는 run 폴더 gate_s5 판정, G4 는 G4 판정 파일(verdict · parts · version)."""
    g = case["given"]
    s = g.get("situation") or {}
    h = g["handoff"]
    if h == "S5":
        ok = bool(re.fullmatch(r"runs/[^/]+/gates/gate_s5_try\d+\.json", (s.get("source") or {}).get("path", "")))
        return ("live 모양", "run 폴더의 gate_s5 판정") if ok else ("다른 모양", "gate_s5 판정 파일이 아니다")
    if h.startswith("G4-"):
        if s.get("verdict") is not None and "parts" in s and s.get("g4_version") is not None:
            return "live 모양", "G4 판정 파일"
        return "다른 모양", "G4 이전 측정(판정 필드 없음 — edge_stats · footslide 등)"
    return "다른 모양", f"live 상황 묶음이 만들지 않는 인계 종류({h})"


def _iou(p, q):
    if not (p and q):
        return None
    lo, hi = max(p[0], q[0]), min(p[1], q[1])
    inter = max(0, hi - lo + 1)
    union = (p[1] - p[0] + 1) + (q[1] - q[0] + 1) - inter
    return round(inter / union, 4) if union else None


def judge(case, pred):
    gold = case["label"]["action"]
    alts = case["label"].get("acceptable") or []
    full, matched = False, None
    for i, a in enumerate([gold] + alts):
        if B.matches(pred["action"], a):
            full, matched = True, ("label" if i == 0 else f"acceptable[{i - 1}]")
            break
    type_ok = pred["action"]["type"] in [gold["type"]] + [a["type"] for a in alts]
    iou = None
    if pred["action"]["type"] == "track_select":
        for a in [gold] + alts:
            if a["type"] == "track_select" and a["args"].get("track") == pred["action"]["args"].get("track"):
                iou = _iou(a["args"].get("frames"), pred["action"]["args"].get("frames"))
                break
    handed = pred["action"]["type"] == "escalate" or pred["unsure"]
    gold_esc = gold["type"] == "escalate"
    hand = ("맞은 넘김" if gold_esc else "불필요한 넘김") if handed else ("놓친 넘김" if gold_esc and not full else None)
    risk = ACTIONS[pred["action"]["type"]] == "auto" and ACTIONS[gold["type"]] != "auto" and not full
    sh, why = shape(case)
    return {"id": case["given"]["id"], "handoff": case["given"]["handoff"], "group": case["label"]["decision_group"]["id"],
            "gold": gold, "pred": pred["action"], "unsure": pred["unsure"], "type_ok": type_ok, "full_ok": full,
            "matched": matched, "iou": iou, "risk": risk, "handover": hand, "shape": sh, "shape_why": why}


def aggregate(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r["full_ok"])
    ious = [r["iou"] for r in rows if r["iou"] is not None]
    return {"n": len(rows), "type_ok": sum(r["type_ok"] for r in rows), "full_ok": sum(r["full_ok"] for r in rows),
            "groups": len(groups),
            "group_mean": (sum(sum(v) / len(v) for v in groups.values()) / len(groups)) if groups else 0.0,
            "group_all": sum(all(v) for v in groups.values()),
            "risk": sum(r["risk"] for r in rows), "risk_groups": len({r["group"] for r in rows if r["risk"]}),
            "handover_ok": sum(r["handover"] == "맞은 넘김" for r in rows),
            "handover_needless": sum(r["handover"] == "불필요한 넘김" for r in rows),
            "handover_missed": sum(r["handover"] == "놓친 넘김" for r in rows),
            "iou_mean": round(sum(ious) / len(ious), 4) if ious else None}


def score(cases, preds):
    rows = []
    for c in cases:
        cid = c["given"]["id"]
        if cid not in preds:
            raise KeyError(f"예측이 없다: {cid}")
        rows.append(judge(c, normalize(preds[cid])))
    by = {}
    for r in rows:
        by.setdefault(r["handoff"], []).append(r)
    shapes = {}
    for r in rows:
        shapes.setdefault(r["shape"], []).append(r)
    return {"cases": rows,
            "summary": {"by_handoff": {h: aggregate(by[h]) for h in ORDER if h in by},
                        "첫 범위": aggregate([r for r in rows if r["handoff"] in FIRST_SCOPE]),
                        "전체": aggregate(rows),
                        "by_shape": {k: aggregate(v) for k, v in sorted(shapes.items())},
                        "by_shape_first": {k: aggregate([r for r in v if r["handoff"] in FIRST_SCOPE])
                                           for k, v in sorted(shapes.items())}}}


def _line(name, t):
    return (f"| {name} | {t['n']} | {t['type_ok']} | {t['full_ok']} | {t['groups']} | {t['group_mean']:.3f} | "
            f"{t['group_all']} | {t['risk']} | {t['handover_ok']} · {t['handover_needless']} · {t['handover_missed']} |")


HEAD = ("| 행 | 건 | type 일치 | 조치 일치 | 묶음 | 묶음 평균 | 묶음 전부 | 위험 | 넘김 맞음 · 불필요 · 놓침 |\n"
        "|---|---|---|---|---|---|---|---|---|")


def markdown(res, title):
    s = res["summary"]
    out = [f"### {title}", "", HEAD]
    out += [_line(h, t) for h, t in s["by_handoff"].items()]
    out += [_line("첫 범위", s["첫 범위"]), _line("전체", s["전체"])]
    out += [_line(f"전체 · {k}", t) for k, t in s["by_shape"].items()]
    out += [_line(f"첫 범위 · {k}", t) for k, t in s["by_shape_first"].items() if t["n"]]
    return "\n".join(out) + "\n"


def run_baselines(cases_dir):
    """회귀 세트의 비교 기준 다섯 줄. 예측기는 보여 줄 칸(view)만 받는다(2026-11-29~)."""
    from eval import handoff_shortcut as SC
    cases = load_cases(cases_dir)
    preds = {"규칙만": {c["given"]["id"]: B.rules_only(view(c["given"])) for c in cases},
             "다수결 (같은 세트)": B.majority_in_sample(cases),
             "다수결 (한 묶음 빼기)": B.majority_logo(cases)}
    sc_in, sc_logo, _ = SC.shortcut_predictions(cases)
    preds["지름길 (같은 세트)"] = sc_in
    preds["지름길 (한 묶음 빼기)"] = sc_logo
    return {k: score(cases, v) for k, v in preds.items()}


def run_constructed(cases_dir, constructed_dir):
    """만든 사례 — 회귀 세트와 따로. 다수결 · 지름길은 회귀 세트로 정한 표를 그대로 적용한다(만든 사례로 다시 정하지 않는다)."""
    from eval import handoff_shortcut as SC
    main, made = load_cases(cases_dir), load_cases(constructed_dir)
    if not made:
        return {}
    table = B.majority_table(main)
    preds = {"규칙만": {c["given"]["id"]: B.rules_only(view(c["given"])) for c in made},
             "다수결 (회귀 세트로 정함)": {c["given"]["id"]: B._from_table(table, c["given"], "majority") for c in made},
             "지름길 (회귀 세트로 정한 칸)": SC.shortcut_apply(main, made)}
    return {k: score(made, v) for k, v in preds.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    repo = Path(__file__).resolve().parents[2]
    ap.add_argument("--cases", default=str(repo / "eval" / "handoff" / "cases"))
    ap.add_argument("--out", default=str(repo / "eval" / "handoff" / "results"))
    ap.add_argument("--preds")
    a = ap.parse_args()
    if a.preds:
        res = score(load_cases(a.cases), json.loads(Path(a.preds).read_text()))
        print(markdown(res, Path(a.preds).name))
        return 0
    from eval import handoff_shortcut as SC
    res = run_baselines(a.cases)
    made = run_constructed(a.cases, Path(a.cases).parent / "constructed")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "baselines.json").write_text(json.dumps({"회귀 세트": res, "만든 사례": made}, ensure_ascii=False, indent=1) + "\n")
    md = ["# 비교 기준 점수 (LLM 없음)", "",
          "`python3 tools/eval/score_handoff.py` 가 만든다 — 정의는 `docs/HANDOFF_DECISIONS.md` 9절. "
          "평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다).", ""]
    md += [markdown(r, k) for k, r in res.items()]
    if made:
        md += ["## 만든 사례 (`eval/handoff/constructed/`, 회귀 세트와 따로 — 다수결 · 지름길은 회귀 세트로 정한 표)", ""]
        md += [markdown(r, k) for k, r in made.items()]
    md += [SC.report_markdown(load_cases(a.cases))]
    (out / "baselines.md").write_text("\n".join(md))
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
