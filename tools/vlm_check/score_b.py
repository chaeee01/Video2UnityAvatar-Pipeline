#!/usr/bin/env python3
"""비전 모델 판단 검증 2차 — 채점: 새 시험지(사람 라벨) 대비 칸 P1~P7 · 기준선, 1차 34건 반복으로 흔들림.

  python3 tools/vlm_check/score_b.py --first ~/data_verify_vlm_1204 --sheet ~/data_verify_vlm_1204/sheet2 \\
      --out ~/data_verify_vlm_1204/b --md eval/vlm_check/results/2026-12-04_b.md

수치만 쓴다(그림 · 영상 · 경로 없음). --md 가 있으면 멈춘다. 결론 절은 사람이 채운다(자리만 둔다).
정의 — 사람 답 = 첫 표시 답. 모델 답 = 새 시험지 1회의 답(실패 · 형식 밖은 '실패'). 맞음 = 모델 답이 사람 답과 같음.
승격 기준(라벨 보기 전에 고정): (1) 사람 "티 남" 중 모델이 "티 남" 이 아닌 비율 ≤ 20% (2) 사람 "안 남" 을 "티 남" 이라 한 비율 ≤ 10%
(3) "항상 안 남" 과 답이 갈린 건에서 모델만 맞음 > 기준선만 맞음, 정확 이항 양측 p < 0.05 (4) 같은 모델 · 조건의 1차 34건 반복에서 갈린 건 ≤ 5.
"""
import argparse
import collections
import hashlib
import json
import os
import sys
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import instruction as I  # noqa: E402
from run_model_b import CELLS, REPEAT_CELLS  # noqa: E402

V, N, U = "visible", "not_visible", "unsure"
KO = {V: "티 남", N: "안 남", U: "모르겠음", None: "실패"}
BINS = [(0, 0), (1, 50), (51, 150), (151, 300), (301, 600), (601, 10 ** 9)]
COMPARE = [("P1", "P2", "모델 등급(video, 예시 없음)"), ("P1", "P3", "예시 효과(flash, video)"), ("P2", "P6", "예시 효과(neon, video)"),
           ("P4b", "P7", "예시 효과(Opus 5.5, 13장)"), ("P4a", "P4b", "Claude 두 종(13장)"), ("P4a", "P5", "회사 간(13장, Fable 5.2 ↔ flash)"),
           ("P4b", "P5", "회사 간(13장, Opus 5.5 ↔ flash)"), ("P1", "P5", "입력 방식(flash, video ↔ 13장)"),
           ("P4a", "P4a-25", "13장 ↔ 25장(Fable 5.2)"), ("P4b", "P4b-25", "13장 ↔ 25장(Opus 5.5)"), ("P7", "P7-25", "13장 ↔ 25장(Opus 5.5 · 예시)"),
           ("P5", "P5-25", "13장 ↔ 25장(flash)"), ("P4b-25", "P7-25", "예시 효과(Opus 5.5, 25장)"), ("P4a-25", "P4b-25", "Claude 두 종(25장)"),
           ("P4a-25", "P5-25", "회사 간(25장, Fable 5.2 ↔ flash)"), ("P4b-25", "P5-25", "회사 간(25장, Opus 5.5 ↔ flash)"),
           ("P1", "P5-25", "입력 방식(flash, video ↔ 25장)")]
GROUPS = [("1차 실행 구성 — 영상 · 13장 (상한 Gemini $40 · Claude $40)", ["P1", "P2", "P3", "P4a", "P4b", "P5", "P6", "P7"]),
          ("추가 실행 — 25장 (선언 b/extra_run_declaration.md)", ["P4a-25", "P4b-25", "P5-25", "P7-25"])]


def binom_p(b, c):
    n, k = b + c, max(b, c)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, j) for j in range(k, n + 1)) / 2 ** n)


def answers(d, labname):
    lab = json.loads((d / "labels" / labname).read_text())
    dup = {t["no"]: t["dup"] for t in json.loads((d / "key" / "order.json").read_text())["trials"]}
    first, second = {}, {}
    for t in lab["trials"]:
        (second if dup[t["no"]] else first)[t["id"]] = t.get("answer")
    return lab, first, second


def check_freeze(d, labname):
    fz = json.loads((d / "labels" / "freeze.json").read_text())
    if hashlib.sha256((d / "labels" / labname).read_bytes()).hexdigest() != fz["sha256"]:
        raise SystemExit(f"[정지] 라벨 sha256 이 얼린 값과 다르다: {d}")
    return fz


def pct(a, b):
    return f"{a}/{b}" + (f" ({100 * a / b:.0f}%)" if b else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--first", required=True)
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--md", required=True)
    a = ap.parse_args()
    first, sheet, out = (Path(os.path.expanduser(x)) for x in (a.first, a.sheet, a.out))
    md = Path(a.md)
    if md.exists():
        raise SystemExit(f"[오류] 이미 있다 — 덮어쓰지 않는다: {md}")
    fz1 = check_freeze(first, "vlm_labels_1204.json")
    fz2 = check_freeze(sheet, "vlm_labels_1204_sheet2.json")
    lab1, h1, _ = answers(first, "vlm_labels_1204.json")
    lab2, H, H2 = answers(sheet, "vlm_labels_1204_sheet2.json")
    key = {c["id"]: c for c in json.loads((sheet / "key" / "key.json").read_text())["cases"]}
    ids = list(key)
    ex = json.loads((out / "examples.json").read_text())
    rep_ids = [c["id"] for c in json.loads((first / "key" / "key.json").read_text())["cases"] if c["id"] not in ex["excluded_from_scoring"]]

    model = collections.defaultdict(dict)          # cell -> id -> answer (sheet2)
    reps = collections.defaultdict(lambda: collections.defaultdict(dict))   # cell -> id -> rep -> answer
    cost, calls, cfg, times = collections.Counter(), collections.Counter(), {}, []
    for p in sorted((out / "raw").glob("*/*.json")):
        r = json.loads(p.read_text())
        ans = (r.get("parsed") or {}).get("answer")
        ans = ans if ans in (V, N, U) else None
        if r["set"] == "sheet2":
            model[r["cell"]][r["id"]] = ans
        else:
            reps[r["cell"]][r["id"]][r["rep"]] = ans
        cost[r["cell"]] += r.get("cost_usd") or 0
        calls[(r["cell"], r["set"])] += 1
        cfg[r["cell"]] = r["config"]
        times += [r["requested_at"], r["responded_at"]]
    for p in sorted((first / "model" / "raw").glob("video_*.json")):          # P1 반복 = 1차 video 3회(같은 설정)
        r = json.loads(p.read_text())
        if r["id"] in rep_ids:
            reps["P1"][r["id"]][r["rep"]] = (r.get("parsed") or {}).get("answer")
    fails = [json.loads(x) for x in (out / "failures.jsonl").read_text().splitlines()] if (out / "failures.jsonl").exists() else []
    runs = [json.loads(p.read_text()) for p in sorted(out.glob("run_*.json"))]
    status = collections.defaultdict(list)
    for r in sorted(runs, key=lambda r: r["finished_at"]):
        for x in r["cells"]:
            if x["status"].startswith(("이번 실행에서 부르지 않음", "이미 다 있음")):
                continue                                   # 다른 공급자 · 이어 돌리기 실행의 기록이 앞 기록을 덮지 않게
            status[(x["cell"], x["set"])].append(x["status"] + (f"({sum(x['calls'].values()) if isinstance(x.get('calls'), dict) else x.get('calls')}회)"
                                                                if x.get("calls") not in (None, 0) else ""))
    status = {k: " → ".join(v) for k, v in status.items()}

    cells = [c["cell"] for c in CELLS if model.get(c["cell"])]
    dec = [i for i in ids if H[i] in (V, N)]
    hv = [i for i in dec if H[i] == V]
    hn = [i for i in dec if H[i] == N]
    base = {"항상 안 남": {i: N for i in ids}, "항상 티 남": {i: V for i in ids}}
    g4 = {i: (V if key[i]["g4_check"] else N) for i in ids if key[i]["has_metric"]}

    L = []
    w = L.append
    w("# 비전 모델 판단 검증 2차 — 새 시험지 148건 · 모델 등급 × 예시 × 회사 (2026-12-04)\n")
    w("1차(`2026-12-04.md`)와 독립된 새 시험지다. 스크립트 `tools/vlm_check/`(make_sheet2 · run_model_b · score_b). 영상 · 라벨 · 응답 원문은 레포 밖.\n")
    w("## 조건\n")
    d1, d2 = lab1["display"], lab2["display"]
    w(f"- 화면 · 한 건 · 지시문은 1차와 같다: Blender 재생 렌더 **정면 · 정사영** 540×960, **25프레임(24fps, 약 1.04초) 반복 재생**, 정지 · 넘기기 · 확대 없음, 사람 1명(사용자).")
    w(f"- 표시 크기: 2차 **{d2['css_w']}×{d2['css_h']}**(창 {d2['win_w']}×{d2['win_h']}, 기기 픽셀 비율 {d2['dpr']}) — 1차 {d1['css_w']}×{d1['css_h']}"
      f"(창 {d1['win_w']}×{d1['win_h']}){' 과 같다' if (d1['css_w'], d1['css_h']) == (d2['css_w'], d2['css_h']) else ' 과 **다르다**'}.")
    nm = sum(key[i]["has_metric"] for i in ids)
    w(f"- 시험지: 재생 프레임이 남은 클립 중 1차 40건을 뺀 **{len(ids)}건**(수치 있음 {nm} · **수치 없음 {len(ids) - nm}**) + 중복 {len(H2)}건 = {len(lab2['trials'])}번. "
      f"뺀 것: " + " · ".join(f"{k} {v}" for k, v in json.loads((sheet / 'key' / 'key.json').read_text())["dropped"].items() if k != "1차 40건") + ".")
    wk = collections.Counter(key[i]["window_kind"] for i in ids)
    w(f"- 구간: " + " · ".join(f"{k} {v}건" for k, v in wk.most_common()) + " — 수치가 없는 클립은 최악 프레임을 몰라 무작위 구간이다.")
    rig = collections.Counter(key[i]["rig"] for i in ids)
    ch = collections.Counter(key[i]["char"] for i in ids)
    clip = collections.Counter(key[i]["clip"] for i in ids)
    w(f"- 캐릭터: " + " · ".join(f"{k} {v}" for k, v in ch.most_common()) + f". 리그 {len(rig)}개. 같은 동작이 여러 리그 판으로 들어간 것 "
      f"{sum(1 for v in clip.values() if v > 1)}개 동작 · {sum(v for v in clip.values() if v > 1)}건 — 서로 독립이 아니다(아래 리그 단위 표).")
    w(f"- 사람 표시 시간: {round((_t(lab2['finished_at']) - _t(lab2['started_at'])) / 60, 1)}분. 라벨은 모델 호출 전에 얼렸다: 새 시험지 sha256 `{fz2['sha256'][:16]}…` · {fz2['frozen_at']}"
      f" (1차 `{fz1['sha256'][:16]}…`). 모델 호출 시각 {min(times) if times else '-'} ~ {max(times) if times else '-'}.")
    dec_sha = hashlib.sha256((out / "extra_run_declaration.md").read_bytes()).hexdigest() if (out / "extra_run_declaration.md").exists() else None
    w(f"- 실행: 1차 실행(영상 · 13장 구성, 상한 Gemini $40 · Claude $40) 뒤, **결과를 보기 전에** 추가 실행을 선언했다(`b/extra_run_declaration.md`, sha256 `{(dec_sha or '-')[:16]}…`): "
      f"25장 칸(P4a-25 · P4b-25 · P5-25 · P7-25)을 더하고 1차 실행에서 빠진 칸 · 반복을 채움, 상한 합계 Gemini $60 · Claude $120. 13장은 상한 때문에 줄였던 것이다(사람은 25장을 봤다).")
    w(f"- 예시 6건(씨앗 {ex['seed']}, 1차 라벨에서 티 남 3 · 안 남 3)은 1차 40건에서 뽑았고 새 시험지와 겹치지 않는다. 반복(흔들림)은 1차 40건 − 예시 6건 = 34건에서 본다.\n")
    w("## 지시문\n")
    w("사람용(1차와 같다):\n")
    w("> " + I.HUMAN + "\n")
    w("모델용 = 사람용 + 답 형식 — 영상 · 25장 칸은 1차와 글자까지 같다(장마다 '프레임 k/25' 를 붙인다). 13장 칸(P4a · P4b · P5 · P7)은 마지막 문장만 \""
      + I.FORMAT_TAIL["frames13"] + "\" 로 바꾸고 장마다 '프레임 k/13' 을 붙인다:\n")
    w("> …" + I.FORMAT_HEAD.strip() + " " + I.FORMAT_TAIL["frames25"] + "\n")
    w(f"예시가 있는 칸: 사람용 문장 → \"{I.EXAMPLES_INTRO}\" → [예시 영상 또는 25장 → \"{I.EXAMPLE_LABEL.format(k='k', ko='티 남', en='visible')}\"] × 6 → \"{I.TARGET_INTRO}\" → 시험 건 → 답 형식.\n")
    w("## 칸 · 설정 · 호출 · 비용\n")
    w("| 칸 | 모델 | 입력 | 예시 | 설정 | 새 시험지 호출 | 1차 34건 반복 | 비용 어림 | 상태 |")
    w("|---|---|---|---|---|---|---|---|---|")
    for c in CELLS:
        k = c["cell"]
        cf_ = cfg.get(k, {})
        sett = " · ".join(str(cf_.get(x)) for x in ("temperature", "thinking", "media_resolution") if cf_.get(x) is not None) or "-"
        st = " / ".join(f"{s}: {status.get((k, s), '-')}" for s in ("sheet2", "rep34") if (k, s) in status)
        w(f"| {k} | {c['model']} | {c['fmt']} | {'6건' if c['examples'] else '없음'} | {sett} | {calls[(k, 'sheet2')]} | "
          f"{'1차 3회 사용' if k == 'P1' else calls[(k, 'rep34')]} | ${cost[k]:.2f} | {st} |")
    fc = collections.Counter(f["cell"] for f in fails)
    w(f"\n실패 호출 {len(fails)}회(" + (" · ".join(f"{k} {v}" for k, v in fc.items()) or "없음") + ") — 채우지 않았다. "
      f"비용 어림 합계 Gemini ${sum(cost[c['cell']] for c in CELLS if c['provider'] == 'gemini'):.2f} · Claude ${sum(cost[c['cell']] for c in CELLS if c['provider'] == 'claude'):.2f}"
      " (단가 `tools/vlm_check/prices.py`, 2026-12-04 확인).\n")
    w("## 사람 라벨\n")
    hc = collections.Counter(H.values())
    same = sum(1 for i in H2 if H2[i] == H[i])
    w(f"- {len(ids)}건(첫 답): 티 남 **{hc[V]}** · 안 남 **{hc[N]}** · 모르겠음 **{hc[U]}**. 성립 조건(각 15건 이상): {'통과' if hc[V] >= 15 and hc[N] >= 15 else '미달'}.")
    w(f"- 수치 있음 {nm}건: 티 남 {sum(1 for i in ids if key[i]['has_metric'] and H[i] == V)} · 안 남 {sum(1 for i in ids if key[i]['has_metric'] and H[i] == N)}"
      f" / 수치 없음 {len(ids) - nm}건: 티 남 {sum(1 for i in ids if not key[i]['has_metric'] and H[i] == V)} · 안 남 {sum(1 for i in ids if not key[i]['has_metric'] and H[i] == N)}.")
    w(f"- 중복 {len(H2)}건 일관성: **{same}/{len(H2)}** 같은 답.\n")

    def right(pred, i):
        return pred.get(i) == H[i]

    w(f"## 승격 기준 (라벨 보기 전에 고정) — 사람 '모르겠음' 제외 {len(dec)}건(티 남 {len(hv)} · 안 남 {len(hn)})\n")
    TH = ("| 칸 | (1) 놓친 티 남 ≤ 20% | (2) 안 남 → 티 남 ≤ 10% | (3) 항상 안 남 대비 모델만 맞음 · 기준선만 맞음 · p | (4) 34건 반복 중 갈린 건 ≤ 5 | 모두 만족 |\n"
          "|---|---|---|---|---|---|")
    verdict = {}
    for gname, gcells in GROUPS:
      w(f"### {gname}\n")
      w(TH)
      for k in [x for x in gcells if x in cells]:
          m = model[k]
          miss = sum(1 for i in hv if m.get(i) != V)
          fa = sum(1 for i in hn if m.get(i) == V)
          b = sum(1 for i in dec if right(m, i) and not right(base["항상 안 남"], i))
          c_ = sum(1 for i in dec if right(base["항상 안 남"], i) and not right(m, i))
          p = binom_p(b, c_)
          rr = reps.get(k, {})
          full = [i for i in rep_ids if len(rr.get(i, {})) >= 2]
          split = sum(1 for i in full if len(set(rr[i].values())) > 1)
          ok = [miss <= 0.2 * len(hv), fa <= 0.1 * len(hn), b > c_ and p < 0.05, bool(full) and len(full) == len(rep_ids) and split <= 5]
          verdict[k] = all(ok)
          w(f"| {k} | {pct(miss, len(hv))} {'✓' if ok[0] else '✗'} | {pct(fa, len(hn))} {'✓' if ok[1] else '✗'} | {b} · {c_} · p = {p:.3g} {'✓' if ok[2] else '✗'} | "
            f"{(f'{split}/{len(full)}' if full else '반복 없음')}{'' if len(full) == len(rep_ids) else f' (34건 중 {len(full)}건만 2회 이상)'} {'✓' if ok[3] else '✗'} | "
            f"{'**만족**' if all(ok) else '아님'} |")
      w("")
    w(f"\n만족한 칸: {', '.join(k for k in cells if verdict[k]) or '없음'}. 칸이 {len(cells)}개라 한 칸이 우연히 넘을 수 있다.\n")

    HEAD = ("| 예측 | 일치 | 사람 티 남 → 티 남 | → 안 남 | → unsure | → 실패 | 사람 안 남 → 티 남 | → 안 남 | → unsure | → 실패 |\n"
            "|---|---|---|---|---|---|---|---|---|---|")

    def row(name, pred, sub, hmap):
        t = collections.Counter((hmap[i], pred.get(i)) for i in sub)
        agree = sum(1 for i in sub if pred.get(i) == hmap[i])
        return (f"| {name} | **{agree}/{len(sub)}** | {t[(V, V)]} | {t[(V, N)]} | {t[(V, U)]} | {t[(V, None)]} | "
                f"{t[(N, V)]} | {t[(N, N)]} | {t[(N, U)]} | {t[(N, None)]} |")

    w("## 일치 · 혼동 표 (건수가 주)\n")
    for title, hmap, sub in ((f"사람 '모르겠음' 제외 — {len(dec)}건", H, dec),
                             (f"사람 '모르겠음' → 티 남 — {len(ids)}건", {i: (V if H[i] == U else H[i]) for i in ids}, ids),
                             (f"사람 '모르겠음' → 안 남 — {len(ids)}건", {i: (N if H[i] == U else H[i]) for i in ids}, ids)):
        w(f"### {title}\n")
        w(HEAD)
        for gname, gcells in GROUPS:
            for k in [x for x in gcells if x in cells]:
                w(row(f"{k} {next(c['model'] for c in CELLS if c['cell'] == k)}" + (" · 25장" if k.endswith("-25") else ""), model[k], sub, hmap))
        for n_, pred in base.items():
            w(row(f"기준선 — {n_}", pred, sub, hmap))
        w("")
    dm = [i for i in dec if key[i]["has_metric"]]
    dn = [i for i in dec if not key[i]["has_metric"]]
    w(f"## 수치 있음 / 없음 (사람 '모르겠음' 제외)\n")
    w(f"| 예측 | 수치 있음 {len(dm)}건 일치 | 수치 없음 {len(dn)}건 일치 |")
    w("|---|---|---|")
    for k in cells:
        w(f"| {k} | {sum(right(model[k], i) for i in dm)}/{len(dm)} | {sum(right(model[k], i) for i in dn)}/{len(dn)} |")
    for n_, pred in base.items():
        w(f"| 기준선 — {n_} | {sum(right(pred, i) for i in dm)}/{len(dm)} | {sum(right(pred, i) for i in dn)}/{len(dn)} |")
    w(f"| 기준선 — G4 기준값(수치 있음만) | {sum(right(g4, i) for i in dm)}/{len(dm)} | (낼 수 없음) |\n")
    w("### 수치 있는 건 — G4 기준값 혼동 표\n")
    w(HEAD)
    w(row("G4 기준값(0.10 초과 10 · 최장 0.11)", g4, dm, H))
    w("")
    w("## 리그 단위 (같은 리그 · 같은 동작의 판이 서로 독립이 아니어서 한 번 더 센다 — 사람 '모르겠음' 제외)\n")
    w("| 리그 | 건 | 사람 티 남 / 안 남 | " + " | ".join(cells) + " | 항상 안 남 |")
    w("|---|---|---|" + "---|" * (len(cells) + 1))
    rigs = sorted({key[i]["rig"] for i in dec})
    beat = collections.Counter()
    for rg in rigs:
        sub = [i for i in dec if key[i]["rig"] == rg]
        bn = sum(right(base["항상 안 남"], i) for i in sub)
        cols = []
        for k in cells:
            s = sum(right(model[k], i) for i in sub)
            beat[k] += (s > bn) - (s < bn)
            cols.append(str(s))
        w(f"| {rg} | {len(sub)} | {sum(H[i] == V for i in sub)} / {sum(H[i] == N for i in sub)} | " + " | ".join(cols) + f" | {bn} |")
    w("\n리그별로 '항상 안 남' 보다 더 맞힌 리그 수 − 덜 맞힌 리그 수: " + " · ".join(f"{k} {beat[k]:+d}" for k in cells) + f" (리그 {len(rigs)}개)\n")
    w("## 칸 사이 비교 (같은 건에서 맞고 틀린 것이 갈린 수 — 정확 이항 양측)\n")
    w(f"비교가 {len([1 for x, y, _ in COMPARE if x in cells and y in cells])}개라 하나쯤 p < 0.05 가 우연히 나올 수 있다.\n")
    w("| 비교 | 앞 칸만 맞음 | 뒤 칸만 맞음 | p |")
    w("|---|---|---|---|")
    for x, y, nm_ in COMPARE:
        if x in cells and y in cells:
            b = sum(1 for i in dec if right(model[x], i) and not right(model[y], i))
            c_ = sum(1 for i in dec if right(model[y], i) and not right(model[x], i))
            w(f"| {nm_}: {x} ↔ {y} | {b} | {c_} | {binom_p(b, c_):.3g} |")
    w("")
    w("## 늘어남 수치 구간별 (수치 있는 건, 0.10 초과 수)\n")
    w("| 구간 | 건 | 사람 티 남 / 안 남 / 모르겠음 | " + " | ".join(f"{k} 티 남" for k in cells) + " | G4 티 남 |")
    w("|---|---|---|" + "---|" * (len(cells) + 1))
    for lo, hi in BINS:
        xs = [i for i in ids if key[i]["has_metric"] and lo <= key[i]["max10"] <= hi]
        hc_ = collections.Counter(H[i] for i in xs)
        w(f"| {lo}{'' if lo == hi else ('~' + (str(hi) if hi < 10 ** 9 else ''))} | {len(xs)} | {hc_[V]} / {hc_[N]} / {hc_[U]} | "
          + " | ".join(str(sum(model[k].get(i) == V for i in xs)) for k in cells) + f" | {sum(key[i]['g4_check'] for i in xs)} |")
    w("")
    w("## 1차 34건 반복 — 칸별 갈린 건\n")
    for k in ["P1"] + REPEAT_CELLS:
        rr = reps.get(k, {})
        full = [i for i in rep_ids if len(rr.get(i, {})) >= 2]
        if full:
            w(f"- {k}: {sum(1 for i in full if len(set(rr[i].values())) > 1)}/{len(full)} 건 갈림"
              + (" (1차 video 3회)" if k == "P1" else " (2회)") + ("" if len(full) == len(rep_ids) else f" — 34건 중 {len(full)}건만"))
        else:
            w(f"- {k}: 반복 없음(" + status.get((k, "rep34"), "부르지 않음") + ")")
    w("\n## 결론\n")
    w("(사람이 채운다)\n")
    md.parent.mkdir(parents=True, exist_ok=True)
    with open(md, "x") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"썼다: {md} · 만족한 칸: {[k for k in cells if verdict[k]]}")
    return 0


def _t(s):
    from datetime import datetime
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


if __name__ == "__main__":
    sys.exit(main())
