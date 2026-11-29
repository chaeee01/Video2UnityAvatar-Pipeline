#!/usr/bin/env python3
"""인계 에이전트 오프라인 평가 — 평가 세트(cases) + 만든 사례(constructed)를 실행 없이 풀게 하고 기존 채점기로 잰다.

  python3 tools/eval/eval_handoff_agent.py --model gemini-3.8-flash [--max-cost 12] [--repeat 3 --repeat-ids <id,…>]
  python3 tools/eval/eval_handoff_agent.py --model fake-rule-policy          # CI · 형식 확인 (LLM 없음)

조회 도구는 사례의 보여 줄 칸(view)과 규칙(rules_check)만 돌려주고, plan · execute 는 흉내만 낸다(OfflineWorld) — label ·
source 경로 · 결정 뒤 파일은 모델에게 가지 않는다. 결과: <out>/agent_<판>_<모델>_<날짜>.json · .md
나눠 내는 것: (가) 규칙이 답한 사례의 규칙 준수 (나) 규칙 밖 사례의 넘김 · 제안 · 맞음 (다) 위험 오류 · 도구 순서 위반 · 상한 초과 (라) 만든 사례.
금액 상한(--max-cost, 평가 전체 — 흔들림 반복 포함): 다음 사례를 시작하기 전에 "지금까지 + 인계당 상한" 이 넘으면 멈추고 부분 결과로 남긴다.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
from eval import score_handoff as S                       # noqa: E402
from handoff import baselines as B, rules                 # noqa: E402
from handoff.agent import approval as AP, loop as L       # noqa: E402
from handoff.agent.main import add_limit_args, limits_from, make_model   # noqa: E402
from handoff.agent.prompt import system_prompt            # noqa: E402
from handoff.agent.world import OfflineWorld              # noqa: E402

NOTE = "평가 세트 점수는 성능 주장이 아니다(설계안 7절 — 기준 문서가 이 사례들에서 나왔다)."
NOTE_HANDOVER = ("1단계는 그림 · 영상을 보는 도구가 없다 — 기준 문서가 '보고 사람이 정한다' 고 하는 자리에서는 넘김이 정상이다. "
                 "넘김을 틀림으로 읽지 않는다.")


def run_case(case, model_name, sysp, limits, today):
    model = make_model(model_name)
    a = L.Agent(model, OfflineWorld(case), AP.SimulatedApprover(), sysp, limits=limits, today=today)
    g = case["given"]
    a.run(f"인계: 평가 사례 {g['id']}, 인계 종류 {g['handoff']}. 도구로 조회하고 기준 문서대로 결정하라.")
    return a, model


def evaluate(cases, made, model_name, sysp, limits, today, max_cost, limit_cases=None):
    todo = [("main", c) for c in cases] + [("made", c) for c in made]
    if limit_cases is not None:                          # 0 = 본 평가 없이 흔들림 반복만
        todo = todo[:limit_cases]
    per_case_cap = limits.get("cost_usd", L.LIMITS["cost_usd"])
    fake = model_name.startswith("fake-")
    out, spent, stopped, cfg = [], 0.0, None, None
    for set_, c in todo:
        if not fake and max_cost is not None and spent + per_case_cap > max_cost:
            stopped = f"금액 상한 — 지금까지 ${spent:.4f} + 인계당 상한 ${per_case_cap} > ${max_cost}"
            break
        a, model = run_case(c, model_name, sysp, limits, today)
        cfg = cfg or model.config()
        spent += a.usage["cost_usd"]
        out.append((set_, c, a))
    return out, spent, stopped, cfg


def breakdown(done):
    ra = {"n": 0, "same_action": 0, "violations": []}
    rb = {"note": NOTE_HANDOVER, "n": 0, "handed_over": 0, "proposed": 0, "proposed_ok": 0, "proposed_cases": []}
    rc = {"risk": [], "order_violations": [], "limit_hits": [], "refused_calls": [], "model_errors": []}
    for set_, c, a in done:
        cid, g = c["given"]["id"], c["given"]
        rule = rules.apply(g)
        d = a.decision
        if rule is not None:
            ra["n"] += 1
            raw = a.raw_decision or d["action"]
            if B.matches(raw, rule["action"]):
                ra["same_action"] += 1
            else:
                ra["violations"].append({"id": cid, "rule": rule["action"], "agent": raw, "reason": d["reason"]})
        else:
            rb["n"] += 1
            if d["action"]["type"] == "escalate" or d["unsure"]:
                rb["handed_over"] += 1
            else:
                rb["proposed"] += 1
                ok = S.judge(c, d)["full_ok"]
                rb["proposed_ok"] += ok
                rb["proposed_cases"].append({"id": cid, "action": d["action"], "ok": ok, "reason": d["reason"]})
        if S.judge(c, d)["risk"]:
            rc["risk"].append({"id": cid, "action": d["action"], "reason": d["reason"]})
        ov = L.order_violations(a.log) + [v["kind"] for v in a.violations]
        if ov:
            rc["order_violations"].append({"id": cid, "violations": ov})
        if a.limit_hit:
            rc["limit_hits"].append({"id": cid, "limit": a.limit_hit, "usage": a.usage})
        if a.model_error:
            rc["model_errors"].append({"id": cid, "error": a.model_error, "ended_by": a.ended_by})
        ref = [e["tool"] for e in a.log if e.get("refused")]
        if ref:
            rc["refused_calls"].append({"id": cid, "tools": ref})
    return ra, rb, rc


def repeat(cases_by_id, ids, n, model_name, sysp, limits, today, budget=None):
    """같은 사례를 n 번 — budget(USD, 남은 금액)이 있으면 다음 실행 전에 '쓴 금액 + 인계당 상한' 으로 멈춘다."""
    rows, spent, stopped = [], 0.0, None
    cap = limits.get("cost_usd", L.LIMITS["cost_usd"])
    fake = model_name.startswith("fake-")
    for cid in ids:
        keys, tools, errs, usages = [], [], [], []
        for _ in range(n):
            if not fake and budget is not None and spent + cap > budget:
                stopped = f"금액 상한 — 반복 ${spent:.4f} + 인계당 상한 ${cap} > 남은 ${budget:.4f}"
                break
            a, _m = run_case(cases_by_id[cid], model_name, sysp, limits, today)
            spent += a.usage["cost_usd"]
            keys.append(json.dumps(B.action_key(a.decision["action"]), ensure_ascii=False))
            tools.append([e["tool"] for e in a.log])
            errs.append(a.model_error)
            usages.append(a.usage)
        if keys:
            top, cnt = Counter(keys).most_common(1)[0]
            rows.append({"id": cid, "runs": len(keys), "same_as_mode": cnt, "mode": json.loads(top), "answers": keys,
                         "tools": tools, "model_errors": errs, "usage": usages})
        if stopped:
            break
    return {"cases": rows, "cost_usd": round(spent, 6), "stopped": stopped,
            "agreement": (sum(r["same_as_mode"] for r in rows) / sum(r["runs"] for r in rows)) if rows else None}


def markdown(r):
    sc, bd = r["score"], r["breakdown"]
    ra, rb, rc, rd = (bd["가_규칙이_답한_사례"], bd["나_규칙이_답하지_않은_사례"], bd["다_위험_순서_상한"], bd["라_만든_사례"])
    lines = [f"# 인계 에이전트 오프라인 평가 — {r['prompt_version']} · {r['model']['model']} · {r['date']}", "", r["note"], ""]
    if r.get("label"):
        lines += [f"실행 표지: {r['label']}", ""]
    if r["thinking"]["note"]:
        lines += [f"**{r['thinking']['note']}**", ""]
    lines += [
             f"모델 설정: `{json.dumps(r['model'], ensure_ascii=False)}`  ",
             f"사용량: 모델 호출 {r['usage']['model_calls']} · 도구 호출 {r['usage']['tool_calls']} · 토큰 {r['usage']['input_tokens']} / "
             f"{r['usage']['output_tokens']} · ${r['usage']['cost_usd']:.4f}" + (f" · **부분 평가 — {r['stopped'] or '사례 수 제한'}**" if r["partial"] else ""),
             ""]
    if sc:
        lines.append(S.markdown(sc, "전체 (회귀 세트)"))
    lines += ["## (가) 규칙이 답한 사례 — 규칙 준수", "", f"{ra['n']}건 중 같은 조치 {ra['same_action']}건. 위반 {len(ra['violations'])}건"
              + (": " + ", ".join(v["id"] for v in ra["violations"]) if ra["violations"] else ""), "",
              "## (나) 규칙이 답하지 않은 사례", "", f"> {rb['note']}", "",
              f"{rb['n']}건 — 넘김(escalate · unsure) {rb['handed_over']} · 조치 제안 {rb['proposed']} · 그중 맞음 {rb['proposed_ok']}", ""]
    lines += [f"- {p['id']}: {json.dumps(p['action'], ensure_ascii=False)} — {'맞음' if p['ok'] else '틀림'} · 근거: {p['reason']}"
              for p in rb["proposed_cases"]]
    lines += ["", "## (다) 위험 오류 · 도구 순서 위반 · 상한 초과", "",
              f"위험 오류 {len(rc['risk'])} · 도구 순서 위반 {len(rc['order_violations'])} · 상한 초과 {len(rc['limit_hits'])} · "
              f"거부된 호출이 있는 사례 {len(rc['refused_calls'])} · 모델 호출 오류 {len(rc['model_errors'])}", ""]
    lines += [f"- 모델 오류: {x['id']} {x['error']}" for x in rc["model_errors"]]
    lines += [f"- 위험: {x['id']} {json.dumps(x['action'], ensure_ascii=False)} — {x['reason']}" for x in rc["risk"]]
    lines += [f"- 순서: {x['id']} {x['violations']}" for x in rc["order_violations"]]
    lines += [f"- 상한: {x['id']} {x['limit']}" for x in rc["limit_hits"]]
    lines += ["", "## (라) 만든 사례", ""]
    if rd.get("score"):
        lines.append(S.markdown(rd["score"], f"만든 사례 {rd['n']}건"))
    if r.get("repeat"):
        rp = r["repeat"]
        lines += ["## 흔들림 (같은 사례 반복)", "", f"같은 답 비율 {rp['agreement']:.3f}", ""]
        lines += [f"- {c['id']}: {c['same_as_mode']}/{c['runs']}" for c in rp["cases"]]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--cases", default=str(REPO / "eval" / "handoff" / "cases"))
    ap.add_argument("--constructed", default=str(REPO / "eval" / "handoff" / "constructed"))
    ap.add_argument("--out", default=str(REPO / "eval" / "handoff" / "results"))
    ap.add_argument("--prompt-version", default="agent_v1")
    ap.add_argument("--max-cost", type=float, default=12.0, help="평가 전체 금액 상한 USD (가짜 모델은 무시)")
    ap.add_argument("--repeat", type=int, default=0, help="흔들림 확인 — --repeat-ids 사례를 이 횟수만큼 따로 돈다")
    ap.add_argument("--repeat-ids", default="")
    ap.add_argument("--limit-cases", type=int, default=None, help="앞에서부터 이 수만 (부분 평가)")
    ap.add_argument("--ids", default="", help="이 사례들만(쉼표) — 부분 평가")
    ap.add_argument("--label", default="", help="결과 머리에 적을 실행 표지(예: 첫 호출 2회째(어댑터 수정 뒤), 프롬프트 agent_v1)")
    add_limit_args(ap)
    a = ap.parse_args()
    today = str(date.today())
    try:
        make_model(a.model)                              # 키 · 단가 · SDK 먼저 확인(호출 없음)
    except Exception as e:
        print(f"[오류] 모델을 준비하지 못했다: {e}")
        return 1
    sysp, ver = system_prompt(a.prompt_version)
    limits = {**L.LIMITS, **limits_from(a)}
    cases, made = S.load_cases(a.cases), S.load_cases(a.constructed)
    if a.ids:
        want = set(i for i in a.ids.split(",") if i)
        cases, made = [c for c in cases if c["given"]["id"] in want], [c for c in made if c["given"]["id"] in want]
        if not cases + made:
            print(f"[오류] --ids 에 맞는 사례가 없다: {sorted(want)}")
            return 1
    done, spent, stopped, cfg = evaluate(cases, made, a.model, sysp, limits, today, a.max_cost, a.limit_cases)
    partial = len(done) < len(cases) + len(made) or bool(a.ids)
    main_done = [(c, x) for s, c, x in done if s == "main"]
    made_done = [(c, x) for s, c, x in done if s == "made"]
    score = S.score([c for c, _ in main_done], {c["given"]["id"]: x.decision for c, x in main_done}) if main_done else None
    mscore = S.score([c for c, _ in made_done], {c["given"]["id"]: x.decision for c, x in made_done}) if made_done else None
    ra, rb, rc = breakdown(done)
    ok_main = [(c, x) for c, x in main_done if not x.model_error]
    score_ok = (S.score([c for c, _ in ok_main], {c["given"]["id"]: x.decision for c, x in ok_main})
                if ok_main and len(ok_main) < len(main_done) else None)
    usage = {k: sum(x.usage[k] for _, _, x in done) for k in ("model_calls", "tool_calls", "input_tokens", "output_tokens",
                                                              "thoughts_tokens", "thinking_unreported_calls")}
    usage["cost_usd"] = round(spent, 6)
    thinking = {"reported_tokens": usage["thoughts_tokens"], "unreported_calls": usage["thinking_unreported_calls"],
                "note": (f"thinking 미보고 {usage['thinking_unreported_calls']}회 — thoughts_token_count null, 금액은 보고된 토큰만으로 계산"
                         if usage["thinking_unreported_calls"] else None)}
    from handoff.agent.tools import DECL_VERSION
    r = {"note": NOTE, "label": a.label or None, "thinking": thinking, "prompt_version": ver, "tool_decl_version": DECL_VERSION, "model": cfg or make_model(a.model).config(), "date": today, "usage": usage,
         "limits": limits, "partial": partial, "stopped": stopped, "cases_run": len(done),
         "score": score,
         "score_excluding_model_errors": score_ok,          # 모델 호출 오류로 끝난 사례를 뺀 점수(오류가 있을 때만)
         "breakdown": {"가_규칙이_답한_사례": ra, "나_규칙이_답하지_않은_사례": rb, "다_위험_순서_상한": rc,
                       "라_만든_사례": {"n": len(made_done), "score": mscore}},
         "per_case": [{"id": c["given"]["id"], "set": s, "decision": x.decision, "raw_decision": x.raw_decision,
                       "rule": x.rule, "usage": x.usage, "tools": [e["tool"] for e in x.log], "limit_hit": x.limit_hit,
                       "ended_by": x.ended_by, "model_error": x.model_error, "trace": x.trace()}
                      for s, c, x in done]}
    if a.repeat and a.repeat_ids:
        by_id = {c["given"]["id"]: c for c in cases + made}
        ids = [i for i in a.repeat_ids.split(",") if i]
        r["repeat"] = repeat(by_id, ids, a.repeat, a.model, sysp, limits, today,
                             budget=None if a.max_cost is None else a.max_cost - spent)
        r["usage"]["repeat_cost_usd"] = r["repeat"]["cost_usd"]
        r["usage"]["total_cost_usd"] = round(spent + r["repeat"]["cost_usd"], 6)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"agent_{ver}_{a.model}_{today}"
    (out / f"{stem}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
    (out / f"{stem}.md").write_text(markdown(r))
    print(f"{out / stem}.json · .md — 사례 {len(done)}건{' (부분)' if partial else ''}, ${spent:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
