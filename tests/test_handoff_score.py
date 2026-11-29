#!/usr/bin/env python3
"""인계 처리 에이전트 0단계 — 채점기 · 예측 형식 · 규칙 층 단위 시험 (작은 가짜 사례, 손계산 값과 대조).

  python3 tests/test_handoff_score.py

docs/HANDOFF_DECISIONS.md 3절(행동 · 등급) · 4절(인자 비교) · 5절(규칙) · 9절(채점 정의)과 코드가 맞는지도 본다.
표준 라이브러리만. LLM 호출 없음.
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
from handoff import predict as P, rules as R, view as V, baselines as B   # noqa: E402
from eval import score_handoff as S                     # noqa: E402

OK = True


def check(label, cond, got=""):
    global OK
    OK &= bool(cond)
    print(f"   {'✅' if cond else '❌'} {label}{'  → ' + str(got)[:300] if got != '' else ''}")


def case(cid, handoff, typ, args, group, acceptable=None, situation=None):
    sit = situation or {"verdict": "CHECK", "parts": {}, "g4_version": 3,
                        "source": {"root": "review", "path": f"x/g4_{cid}.json"}}
    return {"schema": "handoff_decision/2", "set": "main",
            "given": {"id": cid, "date": "2026-10-26", "clip": cid, "character": None, "handoff": handoff,
                      "situation": sit, "inputs": [], "inputs_checked": "2026-11-29"},
            "label": {"action": {"type": typ, "args": args}, "acceptable": acceptable,
                      "decision_group": {"id": group, "size": 0, "evidence": []}}}


S5SIT = {"verdict": "FAIL", "metrics": {}, "reasons": [], "warnings": [],
         "source": {"root": "data", "path": "runs/run_x_20261026_000000/gates/gate_s5_try1.json"}}
EDGE_OLD = {"verdict": None, "verdict_note": "G4 이전 측정", "metrics": {}, "frames": 10,
            "source": {"root": "review", "path": "review_1021/02_wfix/x.json"}}

CASES = [
    case("c1", "G4-sweep", "accept", {"gate": "sweep"}, "A"),
    case("c2", "G4-sweep", "accept", {"gate": "sweep"}, "A"),
    case("c3", "G4-sweep", "escalate", {"kind": "reroute", "detail": "transplant"}, "B",
         acceptable=[{"type": "regenerate", "args": {"kind": "treadmill_sweep"}}]),
    case("c4", "S5", "track_select", {"track": 0, "frames": [0, 79]}, "C", situation=S5SIT),
    case("c5", "S5", "composite_seam", {"a": 3, "b": 5, "cut": 40, "blend": 12}, "D", situation=S5SIT),
    case("c6", "G4-edges", "seam_smooth", {"stages": ["crotch"]}, "E", situation=EDGE_OLD),
    case("c7", "G4-sweep", "escalate", {"kind": "give_up"}, "F"),
    case("c8", "S5", "escalate", {"kind": "rule_change"}, "G", situation=S5SIT),
]
PREDS = {
    "c1": P.prediction("accept", {"gate": "sweep"}),
    "c2": P.prediction("accept", {"gate": "edges"}),                       # type 만 맞음
    "c3": P.prediction("regenerate", {"kind": "treadmill_sweep"}),         # acceptable 로 맞음
    "c4": P.prediction("track_select", {"track": 0, "frames": [0, 59]}),   # 맞음 · IoU 60/80
    "c5": P.prediction("set_point", {"point": [1, 2]}),                    # 틀림 · 위험(정답 advise, 예측 auto)
    "c6": P.prediction("escalate", {"kind": "other"}, unsure=True),        # 불필요한 넘김
    "c7": P.prediction("accept", {"gate": "sweep"}),                       # 놓친 넘김 (propose — 위험 아님)
    "c8": P.prediction("escalate", {"kind": "other"}, unsure=True),        # 맞은 넘김 · kind 틀림
}


def doc_table(section_title):
    """HANDOFF_DECISIONS.md 의 한 절에서 표 행(첫 칸이 `…`)을 읽는다."""
    text = (REPO / "docs" / "HANDOFF_DECISIONS.md").read_text()
    sec = text.split(section_title, 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in sec.splitlines():
        m = re.match(r"\|\s*`([^`]+)`\s*\|(.*)", line)
        if m and m.group(1) not in ("type", "rule_id", "args", "칸"):     # 머리 행
            rows.append((m.group(1), [c.strip() for c in m.group(2).split("|")]))
    return rows


def main():
    print("1. 예측 형식")
    p = P.prediction("accept", {"gate": "sweep"}, reason="r", basis=["situation.parts.sweep.verdict"])
    check("prediction() 의 모양 = action · reason · basis · unsure", set(p) == {"action", "reason", "basis", "unsure"}
          and set(p["action"]) == {"type", "args"}, p)
    check("닫힌 집합 밖은 검사 실패", P.validate({"action": {"type": "run_shell", "args": {}}, "reason": "",
                                             "basis": [], "unsure": False}))
    n = P.normalize({"action": {"type": "run_shell", "args": {}}, "reason": "", "basis": [], "unsure": False})
    check("형식이 틀린 예측은 escalate · unsure 로 (설계안 5절)", n["action"]["type"] == "escalate" and n["unsure"], n)
    check("escalate 의 kind 는 4종 밖이면 검사 실패", P.validate(P.prediction("escalate", {"kind": "maybe"})))

    print("2. 행동 · 등급 · 규칙이 문서와 같다")
    doc = {t: cols[3] for t, cols in doc_table("## 3. 행동 목록")}
    grade = {t: ("human" if "사람에게" in g else re.search(r"\*\*(auto|propose|advise)\*\*", g).group(1))
             for t, g in doc.items()}
    check("3절 행동 목록 = predict.ACTIONS (종류 · 등급)", grade == P.ACTIONS, (grade, P.ACTIONS))
    schema = json.loads((REPO / "eval" / "handoff" / "schema.json").read_text())
    enum = schema["properties"]["label"]["properties"]["action"]["properties"]["type"]["enum"]
    check("schema.json 의 action.type = predict.ACTIONS", sorted(enum) == sorted(P.ACTIONS))
    rule_ids = [t for t, _ in doc_table("## 5. 규칙만으로 되는가")]
    check("5절 규칙 표의 rule_id = rules.RULES", rule_ids == list(R.RULES), (rule_ids, R.RULES))
    args_doc = {t for t, _ in doc_table("## 4. 채점")} | {"hold_pose", "split_clip", "choose_seed"}
    check("4절 채점 표가 모든 행동을 덮는다", set(P.ACTIONS) <= args_doc, set(P.ACTIONS) - args_doc)

    print("3. 규칙 층")
    g = {"id": "g", "handoff": "G4-ground", "situation": {"parts": {"ground": {"verdict": "CHECK"}}}, "context": {"ground_align": False}}
    out = R.apply(g)
    check("바닥 CHECK · 정렬 전 → rebake_ground_align", out and out["action"]["type"] == "rebake_ground_align"
          and "rule:ground-check-rebake" in out["basis"], out)
    g2 = json.loads(json.dumps(g)); g2["context"]["ground_align"] = None
    check("정렬 여부가 null 이면 해당 없음(None) — 추측하지 않는다", R.apply(g2) is None)
    g3 = json.loads(json.dumps(g)); g3["context"]["ground_align"] = True
    check("이미 정렬된 판이면 해당 없음", R.apply(g3) is None)
    g4 = json.loads(json.dumps(g)); g4["handoff"] = "G4-sweep"
    check("다른 인계 종류는 해당 없음", R.apply(g4) is None)

    def edges(top, done, shape="g4"):
        sit = ({"verdict": "CHECK", "parts": {"edges": {"verdict": "CHECK", "max10": 200, "longest": 0.15, "top_pairs": top}},
                "g4_version": 3, "source": {}} if shape == "g4" else
               {"verdict": None, "metrics": {"max10": 200, "longest": 0.15, "top10_at_f_max10": top}, "source": {}})
        return {"id": "e", "handoff": "G4-edges", "clip": "x_run", "situation": sit, "context": {"rig_repairs": {"seam_smooth": done}}}
    out = R.apply(edges({"L_Hip|R_Hip": 100, "L_Hip|L_Knee": 10}, []))
    check("늘어남 — 가랑이 쌍 · 스무딩 없음 → seam_smooth crotch", out and out["action"] == {"type": "seam_smooth", "args": {"stage": "crotch"}}, out)
    out = R.apply(edges({"R_Shoulder|Spine2": 30}, ["crotch"]))
    check("늘어남 — 겨드랑이 쌍 · 가랑이만 한 리그 → seam_smooth armpit", out and out["action"]["args"] == {"stage": "armpit"}, out)
    check("늘어남 — 이미 한 단계면 해당 없음", R.apply(edges({"L_Shoulder|Spine1": 30}, ["armpit", "crotch"])) is None)
    check("늘어남 — Collar 쌍(5-4b 에 줄 없음)은 해당 없음", R.apply(edges({"L_Collar|R_Collar": 30}, [])) is None)
    check("늘어남 — 무릎 Hip|Knee 는 해당 없음", R.apply(edges({"L_Hip|L_Knee": 30}, [])) is None)
    check("늘어남 — 리그 기록이 null 이면 해당 없음", R.apply({**edges({"L_Hip|R_Hip": 30}, []), "context": {"rig_repairs": None}}) is None)
    check("늘어남 — G4 이전 모양도 같은 이름으로 맞춰 같은 답", R.apply(edges({"L_Hip|R_Hip": 30}, [], "old"))["action"]["args"] == {"stage": "crotch"})
    check("늘어남 — 개수 없는 본 쌍 목록은 해당 없음", R.apply(edges(["L_Hip|R_Hip"], [], "old")) is None)

    sys.path.insert(0, str(REPO / "scripts"))
    import g4_rules as GR
    check("발 쓸기 기준값 = scripts/g4_rules.py (RUNBOOK 5.8 발 쓸기 행)", (R.SWEEP_PASS, R.SWEEP_FAIL) == (GR.SWEEP_PASS, GR.SWEEP_FAIL))

    def sweep(clip, worst, role="move"):
        verdict = GR.judge_sweep(worst, worst, role, clip)[0]
        return {"id": "w", "handoff": "G4-sweep", "clip": clip, "context": {"role": role},
                "situation": {"verdict": verdict, "parts": {"sweep": {"verdict": verdict, "worst": worst, "L": worst, "R": worst}},
                              "g4_version": 3, "source": {}}}
    for clip, w, want in [("x_walk_01", -0.05, ("accept", "walk-sweep-accept")), ("x_walk_01", -0.3, ("accept", "walk-sweep-accept")),
                          ("x_run_01", -0.3, ("accept", "run-sweep-by-verdict")), ("x_run_01", -0.1, ("escalate", "run-sweep-by-verdict"))]:
        out = R.apply(sweep(clip, w))
        check(f"발 쓸기 — {clip} {w} → {want[0]} ({want[1]})", out and out["action"]["type"] == want[0]
              and f"rule:{want[1]}" in out["basis"], out)
    out = R.apply(sweep("x_run_01", -0.1))
    check("달리기 FAIL → escalate other · 기준 4", out["action"]["args"]["kind"] == "other" and "기준 4" in out["action"]["args"]["detail"], out)
    check("발 쓸기 수용 제안은 권장 이동 속도(키 필요)를 적는다", "캐릭터 키" in R.apply(sweep("x_walk_01", -0.05))["reason"])
    check("발 쓸기 — 역할 비움은 해당 없음", R.apply(sweep("x_run_01", -0.3, None)) is None)
    check("발 쓸기 — inplace 는 해당 없음", R.apply(sweep("x_walk_01", -0.05, "inplace")) is None)
    check("발 쓸기 — walker 이름은 걷기가 아니다", R.apply(sweep("walker_idle", -0.05)) is None)
    check("발 쓸기 — 종류를 모르는 클립은 해당 없음", R.apply(sweep("x_crawl", -0.05)) is None)
    diff = []
    for p in sorted((REPO / "eval" / "handoff").glob("*/g4sweep-*.json")) + sorted((REPO / "eval" / "handoff").glob("*/cg4sweep-*.json")):
        c = json.loads(p.read_text())
        part = ((c["given"].get("situation") or {}).get("parts") or {}).get("sweep") or {}
        if part.get("verdict") and (c["given"].get("context") or {}).get("role") == "move":
            if R._sweep_grade(V.view(c["given"])) != part["verdict"]:
                diff.append(p.name)
    check("평가 세트 — 나쁜 발 값으로 다시 가른 등급 = 판정 파일의 발 쓸기 등급 (role move)", not diff, diff)

    print("3b. 보여 줄 칸 (view)")
    v_new, v_old = V.view(edges({"L_Hip|R_Hip": 30}, [])), V.view(edges({"L_Hip|R_Hip": 30}, [], "old"))
    check("두 모양이 같은 칸 이름 · 같은 값", v_new == v_old, (v_new, v_old))
    full = {"id": "s", "handoff": "S5", "date": "2026-10-26", "character": "walker", "clip": "a",
            "situation": S5SIT, "inputs": [{"kind": "gate_json"}], "context": {"ground_align": True}}
    vs = V.view(full)
    check("view 에 date · character · source · inputs · clip 이 없다", not {"date", "character", "source", "inputs", "clip"} & set(vs), vs)
    doc10 = {}
    for t, cols in doc_table("## 10. 보여 줄 칸"):
        doc10.setdefault(cols[0], []).append(t)
    check("10절 표 = view.FIELDS (인계 종류 · 칸 · 순서)", doc10 == {h: list(f) for h, f in V.FIELDS.items()}, (doc10, V.FIELDS))

    print("3c. seam_smooth 단계 채점 (4절)")
    gold = {"type": "seam_smooth", "args": {"passes": ["…"], "stages": ["armpit", "crotch"]}}
    check("예측 단계가 정답 단계들의 부분 집합이면 맞음", B.matches({"type": "seam_smooth", "args": {"stage": "armpit"}}, gold))
    check("정답에 없는 단계는 틀림", not B.matches({"type": "seam_smooth", "args": {"stage": "collar"}}, gold))
    check("단계 없는 seam_smooth 는 틀림", not B.matches({"type": "seam_smooth", "args": {}}, gold))

    print("4. 채점 — 손계산과 대조")
    res = S.score(CASES, PREDS)
    rows = {r["id"]: r for r in res["cases"]}
    check("c1 맞음", rows["c1"]["full_ok"] and rows["c1"]["type_ok"])
    check("c2 type 만 맞음", rows["c2"]["type_ok"] and not rows["c2"]["full_ok"])
    check("c3 acceptable 로 맞음", rows["c3"]["full_ok"] and rows["c3"]["matched"] == "acceptable[0]", rows["c3"])
    check("c4 track_select 맞음 · IoU 0.75", rows["c4"]["full_ok"] and rows["c4"]["iou"] == 0.75, rows["c4"])
    check("c5 위험 오류", rows["c5"]["risk"] and not rows["c5"]["full_ok"])
    check("c7 accept(propose) 는 위험 아님", not rows["c7"]["risk"])
    check("c8 넘김 맞음 · 조치는 kind 가 달라 틀림", rows["c8"]["handover"] == "맞은 넘김" and not rows["c8"]["full_ok"]
          and rows["c8"]["type_ok"], rows["c8"])
    check("넘김 분류 c6 불필요 · c7 놓침", rows["c6"]["handover"] == "불필요한 넘김" and rows["c7"]["handover"] == "놓친 넘김")
    t = res["summary"]["전체"]
    check("전체 건수 8 · type 5 · 조치 3", (t["n"], t["type_ok"], t["full_ok"]) == (8, 5, 3), t)
    check("묶음 7개 · 평균 2.5/7 · 전부 맞음 2", t["groups"] == 7 and abs(t["group_mean"] - 2.5 / 7) < 1e-9
          and t["group_all"] == 2, t)
    check("위험 1건 · 1묶음", (t["risk"], t["risk_groups"]) == (1, 1), t)
    check("넘김 맞음 1 · 불필요 1 · 놓침 1", (t["handover_ok"], t["handover_needless"], t["handover_missed"]) == (1, 1, 1), t)
    s5 = res["summary"]["by_handoff"]["S5"]
    check("S5 3건 · 조치 1", (s5["n"], s5["full_ok"]) == (3, 1), s5)
    sw = res["summary"]["by_handoff"]["G4-sweep"]
    check("G4-sweep 4건 · 조치 2 · 묶음 3 (A 0.5 · B 1 · F 0)", (sw["n"], sw["full_ok"], sw["groups"]) == (4, 2, 3)
          and abs(sw["group_mean"] - 0.5) < 1e-9, sw)
    first = res["summary"]["첫 범위"]
    check("첫 범위 = S5 · G4-edges · G4-sweep (8건 전부)", first["n"] == 8, first)
    shape = res["summary"]["by_shape"]
    check("모양 — G4 이전 측정(c6)은 live 와 다른 모양", shape["다른 모양"]["n"] == 1 and shape["live 모양"]["n"] == 7, shape)
    check("모양 표지는 given 에 넣지 않는다", all("shape" not in c["given"] for c in CASES))
    md = S.markdown(res, "시험")
    check("마크다운 표에 인계 종류 · 첫 범위 · 전체 행", all(k in md for k in ("| S5 |", "| 첫 범위 |", "| 전체 |")), md[:300])
    check("예측이 없는 사례는 오류로 멈춘다", _raises(lambda: S.score(CASES, {"c1": PREDS["c1"]})))

    print("\n" + ("✅ 전체 통과" if OK else "❌ 실패 있음"))
    return 0 if OK else 1


def _raises(f):
    try:
        f()
    except (KeyError, ValueError):
        return True
    return False


if __name__ == "__main__":
    sys.exit(main())
