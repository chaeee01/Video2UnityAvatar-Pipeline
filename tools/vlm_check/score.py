#!/usr/bin/env python3
"""비전 모델 판단 검증 실험 (2026-12-04) — 채점: 사람 라벨 대비 모델 2방식 · 기준선 3개.

  python3 tools/vlm_check/score.py --out ~/data_verify_vlm_1204 --md eval/vlm_check/results/2026-12-04.md

읽는 것: key/(대응표 · 순서), labels/(얼린 라벨 — sha256 대조), model/raw/(응답 원문), model/count_tokens.json · run_*.json.
쓰는 것: --md 하나(수치만 — 그림 · 영상 · 경로 없음). 이미 있으면 멈춘다(덮어쓰지 않는다). 결론 절은 사람이 채운다(자리만 둔다).

정의
  사람 답 = 각 건의 첫 표시 답(중복 5건의 두 번째 답은 일관성에만).
  모델 다수결 = 3회 중 2회 이상 같은 답. 아니면 "갈림"(unsure 와 함께 따로 센다). 실패한 회차는 빼고 센다.
  G4 기준선 = scripts/g4_rules.py 의 EDGE_MAX10 10 · LONGEST_MAX 0.11 — 넘으면 "티 남"(라벨을 보기 전에 정해진 값).
  절반 나누기(보조) = 씨앗 1205 로 40건을 반으로 — 한쪽에서 0.10 초과 수 임계를 골라(사람 답 일치 최대, 같으면 작은 값) 다른 쪽에서 잰다. 양방향.
"""
import argparse
import collections
import hashlib
import json
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import instruction  # noqa: E402

V, N, U, S = "visible", "not_visible", "unsure", "split"
KO = {V: "티 남", N: "안 남", U: "모르겠음", S: "갈림", None: "실패"}
BINS = [(0, 0), (1, 50), (51, 150), (151, 300), (301, 600), (601, 10 ** 9)]
METHODS = ("images", "video")


def majority(ans):
    c = collections.Counter(a for a in ans if a)
    if not c:
        return None
    a, n = c.most_common(1)[0]
    return a if n >= 2 else S


def conf(human, pred, ids):
    """사람(티 남 · 안 남) × 예측(티 남 · 안 남 · unsure/갈림 · 실패) 건수."""
    t = collections.Counter()
    for i in ids:
        h, p = human[i], pred.get(i)
        pk = p if p in (V, N) else ("unsure/갈림" if p in (U, S) else "실패")
        t[(h, pk)] += 1
    return t


def agree(human, pred, ids):
    return sum(1 for i in ids if pred.get(i) == human[i])


def row(name, human, pred, ids):
    t = conf(human, pred, ids)
    return (f"| {name} | **{agree(human, pred, ids)}/{len(ids)}** | {t[(V, V)]} | {t[(V, N)]} | {t[(V, 'unsure/갈림')]} | "
            f"{t[(N, V)]} | {t[(N, N)]} | {t[(N, 'unsure/갈림')]} | {t[(V, '실패')] + t[(N, '실패')]} |")


HEAD = ("| 예측 | 일치 | 사람 티 남 → 티 남 | → 안 남 | → unsure·갈림 | 사람 안 남 → 티 남 | → 안 남 | → unsure·갈림 | 실패 |\n"
        "|---|---|---|---|---|---|---|---|---|")


def best_threshold(cases, human, ids):
    cand = sorted({0} | {cases[i]["max10"] for i in ids})
    best = None
    for th in cand:
        s = sum(1 for i in ids if (V if cases[i]["max10"] > th else N) == human[i])
        if best is None or s > best[1]:
            best = (th, s)
    return best[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--md", required=True)
    a = ap.parse_args()
    out, md = Path(os.path.expanduser(a.out)), Path(a.md)
    if md.exists():
        raise SystemExit(f"[오류] 이미 있다 — 덮어쓰지 않는다: {md}")
    fz = json.loads((out / "labels" / "freeze.json").read_text())
    lab_b = (out / "labels" / "vlm_labels_1204.json").read_bytes()
    if hashlib.sha256(lab_b).hexdigest() != fz["sha256"]:
        raise SystemExit("[정지] 라벨 sha256 이 얼린 값과 다르다")
    lab = json.loads(lab_b)
    key = json.loads((out / "key" / "key.json").read_text())
    order = json.loads((out / "key" / "order.json").read_text())
    cases = {c["id"]: c for c in key["cases"]}
    ids = [c["id"] for c in key["cases"]]
    dup = {t["no"]: t["dup"] for t in order["trials"]}
    first, second = {}, {}
    for t in lab["trials"]:
        (second if dup[t["no"]] else first)[t["id"]] = t.get("answer")
    raw = collections.defaultdict(dict)
    usage = collections.defaultdict(lambda: collections.Counter())
    calls = collections.Counter()
    times = []
    for p in sorted((out / "model" / "raw").glob("*.json")):
        r = json.loads(p.read_text())
        ans = (r.get("parsed") or {}).get("answer")
        raw[(r["method"], r["rep"])][r["id"]] = ans if ans in (V, N, U) else None
        calls[r["method"]] += 1
        for k in ("prompt_token_count", "candidates_token_count", "thoughts_token_count"):
            usage[r["method"]][k] += r["usage"].get(k) or 0
        times += [r["requested_at"], r["responded_at"]]
    fails = (out / "model" / "failures.jsonl").read_text().splitlines() if (out / "model" / "failures.jsonl").exists() else []
    ct = json.loads((out / "model" / "count_tokens.json").read_text())
    pin, pout = ct["price_usd_per_1m"]["input"], ct["price_usd_per_1m"]["output"]
    cost = {m: usage[m]["prompt_token_count"] * pin / 1e6 + (usage[m]["candidates_token_count"] + usage[m]["thoughts_token_count"]) * pout / 1e6
            for m in METHODS}
    reps = sorted({r for (_, r) in raw})
    pred = {}
    for m in METHODS:
        for r in reps:
            pred[f"{m} {r}회차"] = raw[(m, r)]
        pred[f"{m} 다수결"] = {i: majority([raw[(m, r)].get(i) for r in reps]) for i in ids}
    pred["기준선 — 항상 안 남"] = {i: N for i in ids}
    pred["기준선 — 항상 티 남"] = {i: V for i in ids}
    pred["기준선 — G4 기준값(0.10 초과 10 · 최장 0.11)"] = {i: V if cases[i]["g4_check"] else N for i in ids}

    hc = collections.Counter(first.values())
    decided = [i for i in ids if first[i] in (V, N)]
    L = []
    w = L.append
    w("# 비전 모델 판단 검증 — 사람의 \"티 남 / 안 남\" 과 Gemini 비교 (2026-12-04)\n")
    w("에이전트 코드 · 에이전트 입력 · 평가 세트와 독립된 실험이다. 스크립트 `tools/vlm_check/`. 영상 · 라벨 · 모델 응답 원문은 레포 밖에 둔다.\n")
    w("## 조건\n")
    d = lab["display"]
    w(f"- 화면: Blender 재생 렌더(`scripts/render_playback.py`) **정면 · 정사영**(카메라가 캐릭터 크기의 2배를 잡는다 — 캐릭터 키가 화면 높이의 절반쯤), 540×960. 게임 카메라가 아니다.")
    w(f"- 한 건: 최악 프레임(f_max10) ±12 의 **25프레임(24fps, 약 1.04초) 반복 재생**, 0.10 초과가 0인 대조 클립은 씨앗 고정 무작위 구간. 클립당 1건, 40건 + 중복 5건 = 45번.")
    w(f"- 표시: 브라우저 canvas(mp4 를 25장으로 풀어 24fps 시각 기준 반복 — 정지 · 넘기기 · 확대 없음). 실제 표시 크기 **{d['css_w']}×{d['css_h']} CSS px**"
      f"(창 {d['win_w']}×{d['win_h']}, 기기 픽셀 비율 {d['dpr']}, 전체 화면 {'예' if d['fullscreen'] else '아니오'}).")
    w(f"- **사람 1명**(사용자). 45번에 {round((_t(lab['finished_at']) - _t(lab['started_at'])) / 60, 1)}분.")
    acc = [i for i in ids if cases[i].get("g4_edges") == "ACCEPTED"]
    w(f"- **수용(ACCEPTED) {len(acc)}건은 사용자가 예전에 Blender 재생으로 보고 받아들인 클립**이다 — 기억이 답에 섞였을 수 있다.")
    ch = collections.Counter(cases[i]["mdir"].split("/")[0].split("_")[0] for i in ids)
    w(f"- 캐릭터 쏠림: " + " · ".join(f"{k} {v}" for k, v in ch.most_common()) + " — 늘어남이 큰 클립이 listener 의 예전 리그에 몰려 있다.")
    nd = sum(1 for i in ids if cases[i]["src"] == "dump")
    w(f"- 수치 출처: G4 판정 {40 - nd}건 · dump2 덤프 {nd}건. 덤프에서 온 최악 프레임은 샘플 간격 때문에 ±1프레임쯤 어긋날 수 있고, 덤프의 최다 본 쌍은 0.05 초과 기준이다.")
    w(f"- 라벨은 모델 호출 전에 얼렸다: sha256 `{fz['sha256'][:16]}…` · {fz['frozen_at']}. 모델 호출 시각 {min(times) if times else '-'} ~ {max(times) if times else '-'}.\n")
    w("## 지시문 (사람 · 모델 같은 문장)\n")
    w("사람용:\n")
    w("> " + instruction.HUMAN + "\n")
    w("모델용(사람용 + 답 형식):\n")
    w("> " + instruction.model_text().replace("\n\n", "\n>\n> ") + "\n")
    w("## 모델 · 설정\n")
    cfg = ct["config"]
    for m in METHODS:
        c = cfg[m]
        w(f"- **{m}**: {c['model']} · {c['sdk']} · temperature {c['temperature']} · thinking_budget {c['thinking_budget']} · "
          f"media_resolution {c['media_resolution']} · 입력 {c['input']} · 응답 {c['response']}")
    w(f"- 설정은 에이전트(`tools/handoff/agent/model_gemini.py` DEFAULTS)와 같다. 3회씩, 중복을 뺀 40건.")
    w(f"- countTokens(한 건, {ct['at']}): images {ct['tokens']['images']:,} · video {ct['tokens']['video']:,} 토큰 → 240회 예상 ${ct['projected_240_usd']}"
      f"(영상 high 위쪽 어림 ${ct.get('projected_240_upper_usd', '-')}). **countTokens 는 생성 설정 없이 잰 값**이다 — Gemini API 의 countTokens 가 "
      f"generation_config 를 받지 않아 영상 방식의 media_resolution HIGH 가 반영되지 않았을 수 있다. 비용 판단은 방식마다 첫 호출의 실제 사용량으로 다시 했다.")
    w(f"- 실측: 호출 {sum(calls.values())}/240 (images {calls['images']} · video {calls['video']}), 실패 {len(fails)}. "
      f"사용량 images 입력 {usage['images']['prompt_token_count']:,} · 출력 {usage['images']['candidates_token_count']:,} · thinking {usage['images']['thoughts_token_count']:,} / "
      f"video 입력 {usage['video']['prompt_token_count']:,} · 출력 {usage['video']['candidates_token_count']:,} · thinking {usage['video']['thoughts_token_count']:,}. "
      f"비용 어림 **${cost['images'] + cost['video']:.2f}**(images ${cost['images']:.2f} · video ${cost['video']:.2f}, 단가 입력 ${pin} · 출력 ${pout} /1M — `tools/handoff/agent/pricing.py`).\n")
    w("## 사람 라벨\n")
    w(f"- 40건(첫 답): 티 남 **{hc[V]}** · 안 남 **{hc[N]}** · 모르겠음 **{hc[U]}**.")
    w(f"- 성립 조건(한쪽 8건 미만이면 접음): 통과(티 남 {hc[V]} · 안 남 {hc[N]}).")
    same = sum(1 for i in second if second[i] == first[i])
    w(f"- 중복 5건 일관성: **{same}/{len(second)}** 같은 답.\n")
    w("## 일치 · 혼동 표 (건수가 주, 퍼센트는 쓰지 않는다)\n")
    for title, hmap, sub in (
            (f"사람 '모르겠음' 제외 — {len(decided)}건", first, decided),
            ("사람 '모르겠음' → 티 남으로 넣은 판 — 40건", {i: (V if first[i] == U else first[i]) for i in ids}, ids),
            ("사람 '모르겠음' → 안 남으로 넣은 판 — 40건", {i: (N if first[i] == U else first[i]) for i in ids}, ids)):
        w(f"### {title}\n")
        w(HEAD)
        for name in pred:
            w(row(name, hmap, pred[name], sub))
        w("")
    w("### 보조 — 절반 나누기 임계(씨앗 1205)\n")
    rnd = random.Random(1205)
    sh = ids[:]
    rnd.shuffle(sh)
    A, B = sh[:20], sh[20:]
    for fit, ev, nm in ((A, B, "A로 고름 → B에서 잼"), (B, A, "B로 고름 → A에서 잼")):
        fd = [i for i in fit if first[i] in (V, N)]
        ed = [i for i in ev if first[i] in (V, N)]
        th = best_threshold(cases, first, fd)
        p = {i: V if cases[i]["max10"] > th else N for i in ids}
        w(f"- {nm}: 임계 0.10 초과 > {th} → {agree(first, p, ed)}/{len(ed)} 일치(사람 '모르겠음' 제외)")
    w("")
    w("## 모델 답의 흔들림 · unsure\n")
    for m in METHODS:
        n_split = sum(1 for i in ids if len({raw[(m, r)].get(i) for r in reps}) > 1)
        n_uns = sum(1 for r in reps for i in ids if raw[(m, r)].get(i) == U)
        maj = collections.Counter(pred[f"{m} 다수결"].values())
        w(f"- {m}: 3회 중 답이 갈린 건 **{n_split}/40** · unsure 답 {n_uns}회(120회 중) · 다수결 분포 "
          + " · ".join(f"{KO[k]} {v}" for k, v in maj.most_common()))
    w("")
    w("## 늘어남 수치 구간별 (0.10 초과 수)\n")
    w("| 구간 | 건 | 사람 티 남 / 안 남 / 모르겠음 | images 다수결 티 남 / 안 남 / 그 밖 | video 다수결 티 남 / 안 남 / 그 밖 | G4 기준 티 남 |")
    w("|---|---|---|---|---|---|")
    for lo, hi in BINS:
        xs = [i for i in ids if lo <= cases[i]["max10"] <= hi]

        def tri(pm):
            c = collections.Counter(pm.get(i) for i in xs)
            return f"{c[V]} / {c[N]} / {len(xs) - c[V] - c[N]}"
        w(f"| {lo}{'' if lo == hi else ('~' + (str(hi) if hi < 10 ** 9 else ''))} | {len(xs)} | {tri(first)} | {tri(pred['images 다수결'])} | "
          f"{tri(pred['video 다수결'])} | {sum(cases[i]['g4_check'] for i in xs)} |")
    w("")
    w("## 리그 판 쌍 (같은 동작, 다른 리그)\n")
    w("| 동작 | 종류 | 리그 | 0.10 초과 | 최장 | 사람 | images 다수결 | video 다수결 | G4 |")
    w("|---|---|---|---|---|---|---|---|---|")
    for i in sorted([i for i in ids if cases[i]["pair"]], key=lambda i: (cases[i]["pair"], cases[i]["max10"])):
        c = cases[i]
        kind = ("수리 뒤" if c["rig"].endswith("_wfix") else "수리 전" if c["rig"] == "listener_apose_06" else "다른 리그") \
            if c["pair_kind"] == "수리 전후" else "리그 바뀜"
        w(f"| {c['pair']} | {kind} | {c['rig']} | {c['max10']} | {c['longest']:.3f} | {KO[first[i]]} | "
          f"{KO[pred['images 다수결'][i]]} | {KO[pred['video 다수결'][i]]} | {'티 남' if c['g4_check'] else '안 남'} |")
    w("")
    w("## 건별 (0.10 초과 수 순)\n")
    w("| 리그 / 클립 | 0.10 초과 | 최장 | 출처 | G4 판정 칸 | 사람 | 중복 답 | images 3회 | video 3회 |")
    w("|---|---|---|---|---|---|---|---|---|")
    for i in sorted(ids, key=lambda i: (cases[i]["max10"], cases[i]["longest"])):
        c = cases[i]
        r3 = lambda m: " ".join({V: "남", N: "안", U: "?", None: "×"}[raw[(m, r)].get(i)] for r in reps)
        w(f"| {c['mdir'].replace('/motions/', ' / ')} | {c['max10']} | {c['longest']:.3f} | {c['src']} | {c.get('g4_edges') or '-'} | "
          f"{KO[first[i]]} | {KO[second[i]] if i in second else ''} | {r3('images')} | {r3('video')} |")
    w("\n(3회 표기: 남 = visible · 안 = not_visible · ? = unsure · × = 실패)\n")
    w("## 결론\n")
    w("(사람이 채운다)\n")
    md.parent.mkdir(parents=True, exist_ok=True)
    with open(md, "x") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"썼다: {md}")
    return 0


def _t(s):
    from datetime import datetime
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


if __name__ == "__main__":
    sys.exit(main())
