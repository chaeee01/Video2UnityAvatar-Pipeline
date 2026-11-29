#!/usr/bin/env python3
"""지름길 점검 — 평가 세트의 given 에서 "내용과 무관한 칸" 하나로 정답 조치를 맞힐 수 있는가 (세트는 고치지 않는다).

  python3 tools/eval/handoff_shortcut.py [--cases eval/handoff/cases] [--data-root ~/data --review-root <검토 폴더>]

한 단계 규칙 = 칸 하나의 값으로 사례를 가르고, 값마다 가장 흔한 조치(동률 · 처음 보는 값은 escalate · unsure)를 고른다.
  같은 세트      값 → 조치 대응을 그 인계 종류의 전 사례로 정한다
  한 묶음 빼기    사례의 결정 묶음을 빼고 정한다 — 사례마다 다른 값(id 같은 칸)은 여기서 맞히지 못한다
후보 칸(내용 아님): situation.verdict 가 null 인가 · situation 의 필드 집합 · situation.source 경로 앞 1 · 2칸 · date ·
character · inputs 의 kind 집합 · context 유무 · context 의 각 칸(값 · null 여부).
수치 칸은 내용이라 후보에서 뺀다 — 참고로 수치 문턱 하나로 가르는 최선을 따로 낸다(문턱은 같은 세트에서 고른다).
--data-root · --review-root 를 주면 고치는 방법 (가)의 입력 유무를 센다 (구현하지 않는다 — 세기만).
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handoff import baselines as B         # noqa: E402
from handoff.predict import prediction     # noqa: E402
from handoff.view import FIELDS, view       # noqa: E402

TOP = 5


def _j(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


def features(case, ctx_keys):
    g = case["given"]
    s = g.get("situation")
    src = ((s or {}).get("source") or {}).get("path", "")
    f = {"situation.verdict 가 null": str((s or {}).get("verdict") is None),
         "situation 의 필드 집합": ",".join(sorted(s)) if s else "(situation 없음)",
         "situation.source 경로 앞 1칸": src.split("/")[0],
         "situation.source 경로 앞 2칸": "/".join(src.split("/")[:2]),
         "date": g["date"], "character": str(g["character"]),
         "inputs 의 kind 집합": ",".join(sorted({x["kind"] for x in g["inputs"]})),
         "context 유무": str("context" in g)}
    ctx = g.get("context") or {}
    for k in ctx_keys:
        f[f"context.{k}"] = _j(ctx[k]) if k in ctx else "(없음)"
        f[f"context.{k} 가 null"] = "(없음)" if k not in ctx else str(ctx[k] is None)
    return f


def view_features(case, _ctx_keys=None):
    """보여 줄 칸(view)의 각 칸 — 값 · null 여부. 비교 기준 "지름길" 과 점검의 기본 (2026-11-29~)."""
    v = view(case["given"])
    f = {}
    for k in FIELDS.get(case["given"]["handoff"], {}):
        f[k] = _j(v[k])
        f[f"{k} 가 null"] = str(v[k] is None)
    return f


def _fit(cases, feat):
    by = {}
    for c in cases:
        by.setdefault(feat(c), []).append(c["label"]["action"])
    return {v: B.majority_choice(a) for v, a in by.items()}


def _pred(table, value, name):
    k = table.get(value)
    if k is None:
        return B.hand_over("처음 보는 값이거나 동률 — 사람에게", [f"baseline:{name}"])
    return prediction(k[0], B.key_to_args(k), reason=f"{name} = {value}", basis=[f"baseline:{name}"])


def _eval(cases, feat, name):
    """(같은 세트 예측, 한 묶음 빼기 예측)."""
    t_all = _fit(cases, feat)
    ins = {c["given"]["id"]: _pred(t_all, feat(c), name) for c in cases}
    logo = {}
    for c in cases:
        gid = c["label"]["decision_group"]["id"]
        t = _fit([x for x in cases if x["label"]["decision_group"]["id"] != gid], feat)
        logo[c["given"]["id"]] = _pred(t, feat(c), name)
    return ins, logo


def _numeric_leaves(s, pre=""):
    out = {}
    for k, v in (s or {}).items():
        if k == "source":
            continue
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out[pre + k] = float(v)
        elif isinstance(v, dict):
            out.update(_numeric_leaves(v, pre + k + "."))
    return out


def by_handoff(cases):
    out = {}
    for c in cases:
        out.setdefault(c["given"]["handoff"], []).append(c)
    return out


def rank(cases, mode="view"):
    """인계 종류마다 칸 후보 전부의 점수 → (목록, 수치 참고).
    mode="view" — 보여 줄 칸(내용) 전부 / "raw" — 원본 given 의 내용 무관 칸(0단계 점검)."""
    from eval import score_handoff as S
    feats = view_features if mode == "view" else features
    leaves_of = (lambda c: _numeric_leaves({k: v for k, v in view(c["given"]).items() if k not in ("id", "handoff")})) \
        if mode == "view" else (lambda c: _numeric_leaves(c["given"].get("situation")))
    res = {}
    for h, cs in by_handoff(cases).items():
        ctx_keys = sorted({k for c in cs for k in (c["given"].get("context") or {})})
        names = list(feats(cs[0], ctx_keys))
        if not names:               # 보여 줄 칸이 없는 인계 종류(G2r 등 — 10절 표에 없다)
            continue
        rows = []
        for n in names:
            ins, logo = _eval(cs, lambda c, n=n: feats(c, ctx_keys)[n], n)
            si, sl = S.score(cs, ins)["summary"]["전체"], S.score(cs, logo)["summary"]["전체"]
            values = Counter(feats(c, ctx_keys)[n] for c in cs)
            rows.append({"field": n, "values": len(values), "in": si, "logo": sl, "pred_in": ins, "pred_logo": logo})
        rows.sort(key=lambda r: (-r["logo"]["full_ok"], -r["logo"]["group_mean"], -r["in"]["full_ok"], r["field"]))
        # 수치 참고 — 문턱 하나 (같은 세트에서 고른다)
        best = None
        leaves = sorted({k for c in cs for k in leaves_of(c)})
        for leaf in leaves:
            vals = sorted({leaves_of(c).get(leaf) for c in cs} - {None})
            for lo, hi in zip(vals, vals[1:]):
                thr = (lo + hi) / 2

                def side(c, leaf=leaf, thr=thr):
                    v = leaves_of(c).get(leaf)
                    return "없음" if v is None else ("≤" if v <= thr else ">")
                ins, _ = _eval(cs, side, f"{leaf} {thr:g}")
                si = S.score(cs, ins)["summary"]["전체"]
                k = (si["full_ok"], si["group_mean"])
                if best is None or k > best[0]:
                    best = (k, leaf, thr, si)
        res[h] = {"rows": rows, "numeric": best and {"field": best[1], "threshold": best[2], "in": best[3]}}
    return res


def shortcut_predictions(cases, mode="view"):
    """비교 기준 "지름길" — 인계 종류마다 (같은 세트) 가장 잘 맞힌 칸 · (한 묶음 빼기) 가장 잘 맞힌 칸으로 예측.
    칸 선택은 전체 세트로 한다(그 자체가 답을 본 선택이다 — 지름길이 있는지의 상한을 재는 용도).
    같은 세트 줄은 값 수 < 묶음 수 인 칸만 후보 — 묶음마다 값이 다른 칸(run 경로 등)은 답을 외우는 것이라 뺀다."""
    r = rank(cases, mode)
    ins, logo, chosen = {}, {}, {}
    for c in cases:                 # 칸이 없는 인계 종류 — 넘긴다
        if c["given"]["handoff"] not in r:
            ins[c["given"]["id"]] = logo[c["given"]["id"]] = B.hand_over("보여 줄 칸이 없는 인계 종류", ["baseline:shortcut"])
    for h, v in r.items():
        # 같은 세트는 값 수가 묶음 수 이상인 칸(묶음마다 다른 값 = 외우기)을 고르지 않는다 — 규칙이라 부를 수 없다
        groups = v["rows"][0]["in"]["groups"]
        cand = [x for x in v["rows"] if x["values"] < groups] or v["rows"]
        best_in = max(cand, key=lambda x: (x["in"]["full_ok"], x["in"]["group_mean"], -x["values"]))
        best_logo = v["rows"][0]
        ins.update(best_in["pred_in"])
        logo.update(best_logo["pred_logo"])
        chosen[h] = {"같은 세트": best_in["field"], "한 묶음 빼기": best_logo["field"]}
    return ins, logo, chosen


def shortcut_apply(train, other, mode="view"):
    """회귀 세트(train)에서 한 묶음 빼기로 가장 잘 맞힌 칸 · 그 칸의 값 → 조치 대응(전 사례로)을 정해 다른 사례에 적용."""
    r = rank(train, mode)
    feats = view_features if mode == "view" else features
    out = {}
    for c in other:
        h = c["given"]["handoff"]
        if h not in r:
            out[c["given"]["id"]] = B.hand_over("보여 줄 칸이 없는 인계 종류", ["baseline:shortcut"])
            continue
        field = r[h]["rows"][0]["field"]
        cs = [x for x in train if x["given"]["handoff"] == h]
        table = _fit(cs, lambda x: feats(x, None)[field])
        out[c["given"]["id"]] = _pred(table, feats(c, None)[field], field)
    return out


def common_fields(cases):
    """고치는 방법 (나) — 인계 종류마다 모든 사례에 있는 situation 칸."""
    out = {}
    for h, cs in by_handoff(cases).items():
        sets = [set((c["given"].get("situation") or {}).keys()) for c in cs]
        common = set.intersection(*sets) if sets else set()
        out[h] = {"common": sorted(common), "union": sorted(set.union(*sets)) if sets else [],
                  "cases_with_metrics_in_common": sum(1 for c in cs if (common - {"source", "verdict"}))}
    return out


def fix_a_counts(cases, data_root, review_root):
    """고치는 방법 (가) — G4 이전 측정 사례에 결정 전 animated.blend 가 남았는가 (센다 — 다시 재지 않는다)."""
    from eval import score_handoff as S
    rows = []
    for c in cases:
        if not c["given"]["handoff"].startswith("G4-") or S.shape(c)[0] == "live 모양":
            continue
        src = c["given"]["situation"]["source"]
        f = Path(review_root if src["root"] == "review" else data_root) / src["path"]
        d = json.loads(f.read_text()) if f.exists() else {}
        b = d.get("blend") or d.get("anim") or ""
        rel = ("06_rig/" + b.split("/data/06_rig/")[1]) if "/data/06_rig/" in b else None
        if rel and not rel.endswith(".blend"):
            rel = rel.rstrip("/") + "/animated.blend"
        p = Path(data_root) / rel if rel else None
        exists = bool(p and p.exists())
        before = exists and os.path.getmtime(p) <= os.path.getmtime(f)
        rows.append({"id": c["given"]["id"], "measure": src["path"], "blend": rel, "blend_exists": exists,
                     "blend_not_newer_than_measure": before})
    return rows


def _rank_md(cases, mode, title, note):
    r = rank(cases, mode)
    _, _, chosen = shortcut_predictions(cases, mode)
    out = [title, "", note, ""]
    for h, v in r.items():
        n = v["rows"][0]["in"]["n"]
        out += [f"### {h} ({n}건 · {v['rows'][0]['in']['groups']}묶음) — 지름길 줄에 쓴 칸: "
                f"같은 세트 `{chosen[h]['같은 세트']}` / 한 묶음 빼기 `{chosen[h]['한 묶음 빼기']}`", "",
                "| 칸 | 값 수 | 같은 세트 조치 일치 | 묶음 평균 | 한 묶음 빼기 조치 일치 | 묶음 평균 |", "|---|---|---|---|---|---|"]
        for x in v["rows"][:TOP]:
            out.append(f"| `{x['field']}` | {x['values']} | {x['in']['full_ok']}/{n} | {x['in']['group_mean']:.3f} | "
                       f"{x['logo']['full_ok']}/{n} | {x['logo']['group_mean']:.3f} |")
        nm = v["numeric"]
        if nm:
            out.append(f"\n참고 — 수치 문턱 하나(내용): `{nm['field']}` ≤ {nm['threshold']:g} → 같은 세트 "
                       f"{nm['in']['full_ok']}/{n}, 묶음 평균 {nm['in']['group_mean']:.3f}")
        out.append("")
    return out


def report_markdown(cases, data_root=None, review_root=None):
    out = _rank_md(cases, "view", "## 지름길 점검 — 보여 줄 칸(view) 하나로 가르기 (비교 기준 \"지름길\" 줄)",
                   "예측기가 받는 칸(`tools/handoff/view.py`, 근거 줄은 HANDOFF_DECISIONS 10절)마다 한 단계 규칙. 인계 종류마다 상위 5개"
                   "(한 묶음 빼기의 조치 일치 순). 값 수 = 그 칸이 가진 서로 다른 값의 수. 이 칸들은 내용이다 — 기준 문서의 판단과 같은 칸이 남아야 한다.")
    out += _rank_md(cases, "raw", "## 참고 — 원본 given 의 내용과 무관한 칸 하나로 가르기 (0단계 점검, 예측기에게는 보이지 않는다)",
                    "date · character · source 경로 · inputs · context 의 칸 등. 보여 줄 칸으로 좁히기 전 세트에 지름길이 어디 있었는지의 기록.")
    cf = common_fields(cases)
    out += ["### 고치는 방법 (나) — 종류마다 공통 칸만 보여 주면", "",
            "| 인계 | 공통 situation 칸 | 전체 칸(합집합) | 공통 칸에 수치가 남는 사례 |", "|---|---|---|---|"]
    for h, v in cf.items():
        out.append(f"| {h} | {', '.join(v['common']) or '—'} | {', '.join(v['union'])} | {v['cases_with_metrics_in_common']} |")
    if data_root and review_root:
        rows = fix_a_counts(cases, data_root, review_root)
        out += ["", "### 고치는 방법 (가) — G4 이전 측정 사례의 결정 전 animated.blend", "",
                f"대상 {len(rows)}건 · blend 경로 있음 {sum(1 for x in rows if x['blend'])} · 맥 미러에 있음 "
                f"{sum(x['blend_exists'] for x in rows)} · 측정 파일보다 새로 쓰이지 않음 {sum(x['blend_not_newer_than_measure'] for x in rows)}", "",
                "| 사례 | 측정 파일 | blend | 있음 | 측정보다 새로 쓰이지 않음 |", "|---|---|---|---|---|"]
        out += [f"| {x['id']} | {x['measure']} | {x['blend']} | {x['blend_exists']} | {x['blend_not_newer_than_measure']} |"
                for x in rows]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    repo = Path(__file__).resolve().parents[2]
    ap.add_argument("--cases", default=str(repo / "eval" / "handoff" / "cases"))
    ap.add_argument("--data-root")
    ap.add_argument("--review-root")
    a = ap.parse_args()
    from eval import score_handoff as S
    print(report_markdown(S.load_cases(a.cases), a.data_root and os.path.expanduser(a.data_root),
                          a.review_root and os.path.expanduser(a.review_root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
