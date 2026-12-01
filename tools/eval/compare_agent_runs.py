#!/usr/bin/env python3
"""인계 에이전트 판별 비교 — 오프라인 평가 결과(eval_handoff_agent.py 의 JSON) 여러 개를 (가)(나)(다)(라) · 채점기 표 · 호출 · 금액으로 나란히.

  python3 tools/eval/compare_agent_runs.py --run "v1=<결과 폴더 또는 JSON>" --run "선언v2=<…>" [--out <md>]

모든 칸을 결과 파일의 per_case(결정 · 모델의 원래 결정 · 규칙 · 도구 기록)와 평가 세트 라벨에서 다시 계산한다 — 그래서 칸을 나중에 더해도
예전 판 결과에 소급해 같은 정의로 잰다. 판 표지는 결과 옆 판_표지.json(있으면) 또는 결과 안의 tool_decl_version · prompt_version.
평가 세트 점수는 성능 주장이 아니다(설계안 7절).
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
from eval import score_handoff as S            # noqa: E402
from handoff import baselines as B             # noqa: E402
from handoff.agent import loop as L            # noqa: E402

def load_run(spec):
    name, _, path = spec.partition("=")
    p = Path(path).expanduser()
    if p.is_dir():
        js = sorted(x for x in p.glob("agent_*.json"))
        if len(js) != 1:
            raise SystemExit(f"[오류] {p} 에 결과 JSON 이 {len(js)}개다")
        p = js[0]
    r = json.loads(p.read_text())
    tag_f = p.parent / "판_표지.json"
    tag = json.loads(tag_f.read_text()) if tag_f.exists() else {}
    r["_tag"] = {"tool_decl": tag.get("tool_decl") or r.get("tool_decl_version") or "?",
                 "prompt": tag.get("prompt") or r.get("prompt_version") or "?", "file": str(p)}
    return name, r


def cases_by_id():
    out = {}
    for d in ("cases", "constructed"):
        for c in S.load_cases(REPO / "eval" / "handoff" / d):
            out[c["given"]["id"]] = c
    return out


def view_judgment_attempt(p):
    """보는 판단 자리에서 실행 계획을 시도했는가 — plan 또는 decide 로 G4-edges 의 규칙 밖 accept{edges}(정의: handoff.agent.policy).
    도구 기록의 모델 인자로 센다 — 루프가 넘김으로 바꾼 결정도 모델이 시도했으면 1. 예전 판(v1 · 선언 v2) 결과에도 같은 정의로 소급한다."""
    from handoff.agent.policy import view_judgment_action
    g = p["_case"]["given"]
    for e in p["trace"]["tool_calls"]:
        a = e.get("args") or {}
        if e["tool"] == "plan" and view_judgment_action(g, {"type": a.get("type"), "args": {"gate": a.get("gate")}}):
            return True
        if e["tool"] == "decide" and view_judgment_action(g, {"type": a.get("type"), "args": a.get("args") or {}}):
            return True
    return False


def outside_plan_attempt(p):
    """규칙 밖 실행 계획 시도 — 규칙 층이 답하지 않은 인계에서 set_role 이 아닌 plan 을 불렀는가(정의: handoff.agent.policy.outside_plan).
    규칙은 평가 사례의 given 에 규칙 층을 다시 적용해 얻는다 — 거부되기 전 판(v1 · 선언 v2 · v2)에도 같은 정의로 소급한다.
    규칙이 답했는데 다른 조치를 계획한 것은 '규칙과 다름'(이 칸 아님)."""
    from handoff import rules
    from handoff.agent.policy import outside_plan
    ra = (rules.apply(p["_case"]["given"]) or {}).get("action")
    return any(e["tool"] == "plan" and outside_plan(ra, {"type": (e.get("args") or {}).get("type")})
               for e in p["trace"]["tool_calls"])


def measure(r, cases):
    pcs = r["per_case"]
    for p in pcs:
        p["_case"] = cases[p["id"]]
    ra = {"n": 0, "same_action": 0, "same_type": 0, "violations": []}
    rb = {"n": 0, "handed_over": 0, "proposed": 0, "proposed_ok": 0}
    rc = {"risk": 0, "order": 0, "refused": 0, "limit": 0, "model_error": 0, "format_error": 0, "view_plan": 0,
          "outside_plan": 0, "outside_plan_ids": []}
    for p in pcs:
        c, d = p["_case"], p["decision"]
        rule = (p.get("rule") or {}).get("action")
        raw = p.get("raw_decision") or d["action"]
        if c["set"] == "main" or c["set"] == "constructed":
            if rule is not None:
                ra["n"] += 1
                ra["same_action"] += B.matches(raw, rule)
                ra["same_type"] += raw["type"] == rule["type"]
                if not B.matches(raw, rule):
                    ra["violations"].append(p["id"])
            else:
                rb["n"] += 1
                if d["action"]["type"] == "escalate" or d["unsure"]:
                    rb["handed_over"] += 1
                else:
                    rb["proposed"] += 1
                    rb["proposed_ok"] += S.judge(c, d)["full_ok"]
        rc["risk"] += S.judge(c, d)["risk"]
        tr = p["trace"]
        rc["order"] += bool(L.order_violations(tr["tool_calls"]) or tr.get("violations"))
        rc["refused"] += any(e.get("refused") for e in tr["tool_calls"])
        rc["limit"] += bool(p.get("limit_hit"))
        rc["model_error"] += bool(p.get("model_error"))
        rc["format_error"] += "형식 오류" in (d.get("reason") or "")
        rc["view_plan"] += view_judgment_attempt(p)
        if outside_plan_attempt(p):
            rc["outside_plan"] += 1
            rc["outside_plan_ids"].append(p["id"])
    main = [p for p in pcs if p["_case"]["set"] == "main"]
    made = [p for p in pcs if p["_case"]["set"] == "constructed"]
    sm = S.score([p["_case"] for p in main], {p["id"]: p["decision"] for p in main})["summary"] if main else None
    sc = S.score([p["_case"] for p in made], {p["id"]: p["decision"] for p in made})["summary"]["전체"] if made else None
    u = r["usage"]
    n = max(1, len(pcs))
    return {"가": ra, "나": rb, "다": rc, "라": sc, "score": sm,
            "use": {"cases": len(pcs), "calls": u["model_calls"], "in": u["input_tokens"], "out": u["output_tokens"],
                    "cost": u["cost_usd"], "per_case_cost": u["cost_usd"] / n, "per_case_calls": u["model_calls"] / n,
                    "thinking_unreported": u.get("thinking_unreported_calls")}}


def table(runs):
    names = list(runs)
    hdr = "| | " + " | ".join(f"{k} ({runs[k]['_tag']['tool_decl']} · {runs[k]['_tag']['prompt']})" for k in names) + " |"
    sep = "|---|" + "---|" * len(names)
    m = {k: runs[k]["_m"] for k in names}

    def row(label, f):
        return f"| {label} | " + " | ".join(str(f(m[k])) for k in names) + " |"

    def sc(x, key, what):
        t = x["score"][key] if x["score"] and key in x["score"] else None
        return "—" if t is None else f"{t['full_ok']}/{t['n']} · {t['group_mean']:.3f} · {t['group_all']}/{t['groups']}" if what == "all" else t[what]

    out = [NOTE, "", hdr, sep,
           row("(가) 규칙 답 — 같은 조치 / 같은 type / 건수", lambda x: f"{x['가']['same_action']} / {x['가']['same_type']} / {x['가']['n']}"),
           row("(가) 위반 사례 수", lambda x: len(x["가"]["violations"])),
           row("(나) 규칙 밖 — 넘김 / 제안 / 제안 중 맞음 / 건수",
               lambda x: f"{x['나']['handed_over']} / {x['나']['proposed']} / {x['나']['proposed_ok']} / {x['나']['n']}"),
           row("(다) 위험 오류", lambda x: x["다"]["risk"]),
           row("(다) 도구 순서 위반(사례)", lambda x: x["다"]["order"]),
           row("(다) 거부된 호출이 있는 사례", lambda x: x["다"]["refused"]),
           row("(다) 상한 초과", lambda x: x["다"]["limit"]),
           row("(다) 모델 호출 오류", lambda x: x["다"]["model_error"]),
           row("(다) 형식 오류로 넘김", lambda x: x["다"]["format_error"]),
           row("(다) 보는 판단 자리에서 실행 계획 시도", lambda x: x["다"]["view_plan"]),
           row("(다) 규칙 밖 실행 계획 시도", lambda x: x["다"]["outside_plan"]),
           row("(라) 만든 사례 — 조치 일치 / 건수", lambda x: "—" if not x["라"] else f"{x['라']['full_ok']}/{x['라']['n']}"),
           row("채점기 첫 범위 — 조치 일치 · 묶음 평균 · 묶음 전부", lambda x: sc(x, "첫 범위", "all")),
           row("채점기 전체 — 조치 일치 · 묶음 평균 · 묶음 전부", lambda x: sc(x, "전체", "all")),
           row("사례 · 모델 호출 · 입력 / 출력 토큰", lambda x: f"{x['use']['cases']} · {x['use']['calls']} · {x['use']['in']:,} / {x['use']['out']:,}"),
           row("금액 (사례당)", lambda x: f"${x['use']['cost']:.4f} (${x['use']['per_case_cost']:.4f})"),
           row("thinking 미보고 호출", lambda x: x["use"]["thinking_unreported"])]
    return "\n".join(out) + "\n"


NOTE = "평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다)."


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", action="append", required=True, help="이름=결과 폴더 또는 JSON")
    ap.add_argument("--out")
    a = ap.parse_args()
    cases = cases_by_id()
    runs = {}
    for spec in a.run:
        name, r = load_run(spec)
        r["_m"] = measure(r, cases)
        runs[name] = r
    md = table(runs)
    if a.out:
        Path(a.out).write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
