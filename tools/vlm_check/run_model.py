#!/usr/bin/env python3
"""비전 모델 판단 검증 실험 (2026-12-04) — 2단계: 사람이 본 것과 같은 구간을 Gemini 에게 보여 주고 답을 받는다.

  GEMINI_API_KEY=… python tools/vlm_check/run_model.py --out ~/data_verify_vlm_1204 [--cap 8] [--count-only]

순서(하나라도 어긋나면 멈춘다):
  1. 라벨이 얼려졌는지 — labels/freeze.json 의 sha256 = labels/vlm_labels_1204.json 의 sha256. 없으면 모델을 부르지 않는다.
  2. countTokens — 한 건을 두 방식으로 재고 240회 예상 비용을 낸다(출력은 thinking 상한 1024 + 답 256 으로 위쪽을 잡음).
     예상이 --cap 을 넘으면 멈춘다. 결과는 model/count_tokens.json.
  3. 240회 = 중복을 뺀 40건 × 두 방식 × 3회. 방식마다 첫 호출의 실제 사용량으로 예상을 다시 내고 넘으면 멈춘다.
     호출마다 응답 원문을 model/raw/<방식>_<id>_r<k>.json 에 쓴다(요청 · 응답 시각, 사용량, 설정 — 키는 쓰지 않는다).
     이미 있는 응답 파일은 다시 부르지 않는다(이어 돌리기). 실패한 호출은 model/failures.jsonl 에 남기고 채우지 않는다.

두 방식(사람이 본 mp4 와 같은 픽셀):
  images — mp4 를 ffmpeg 로 푼 25장(PNG), 각 장 앞에 "프레임 k/25" 글. media_resolution 기본(지정 안 함).
  video  — 같은 mp4 를 inline 으로, video_metadata.fps = 24, media_resolution HIGH.
설정은 에이전트와 같다(tools/handoff/agent/model_gemini.py DEFAULTS — temperature 0.2 · thinking_budget 1024).
키는 환경 변수 GEMINI_API_KEY 만 읽는다. GOOGLE_API_KEY 도 있으면 멈춘다(어느 키가 쓰였는지 헷갈리지 않게).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import instruction  # noqa: E402
from handoff.agent.model_gemini import DEFAULTS  # noqa: E402
from handoff.agent import pricing  # noqa: E402

MODEL = "gemini-3.8-flash"
METHODS = ("images", "video")
REPS = 3
OUT_EST = 1024 + 256
SCHEMA = {"type": "OBJECT", "properties": {"answer": {"type": "STRING", "enum": ["visible", "not_visible", "unsure"]},
                                           "reason": {"type": "STRING"}}, "required": ["answer", "reason"]}


def stamp():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def check_frozen(out):
    fz = out / "labels" / "freeze.json"
    lab = out / "labels" / "vlm_labels_1204.json"
    if not fz.exists() or not lab.exists():
        raise SystemExit("[정지] 라벨이 얼려지지 않았다(labels/freeze.json) — 모델을 부르지 않는다")
    f = json.loads(fz.read_text())
    h = hashlib.sha256(lab.read_bytes()).hexdigest()
    if h != f["sha256"]:
        raise SystemExit("[정지] 라벨 sha256 이 얼린 값과 다르다 — 모델을 부르지 않는다")
    return f


def frames_png(mp4):
    """mp4 → 25장 PNG 바이트(사람이 본 것과 같은 디코딩 결과)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "image2pipe", "-vcodec", "png", "-"],
                       capture_output=True, check=True)
    data, out, sig = p.stdout, [], b"\x89PNG\r\n\x1a\n"
    idx = [i for i in range(len(data)) if data.startswith(sig, i)]
    for a, b in zip(idx, idx[1:] + [len(data)]):
        out.append(data[a:b])
    if len(out) != 25:
        raise SystemExit(f"[오류] 프레임 {len(out)} ≠ 25: {mp4.name}")
    return out


class Caller:
    def __init__(self, cap, today):
        from google import genai
        from google.genai import types
        if os.environ.get("GOOGLE_API_KEY"):
            raise SystemExit("[정지] GOOGLE_API_KEY 도 설정돼 있다 — GEMINI_API_KEY 만 둔다")
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise SystemExit("[정지] 환경 변수 GEMINI_API_KEY 가 없다")
        self.t, self.client = types, genai.Client(api_key=key)
        self.sdk = f"google-genai {genai.__version__}"
        self.pin, self.pout = pricing.price(MODEL, today)
        self.cap, self.spent, self.lock = cap, 0.0, threading.Lock()

    def contents(self, method, mp4):
        T = self.t
        parts = [T.Part(text=instruction.model_text())]
        if method == "images":
            for k, png in enumerate(frames_png(mp4), 1):
                parts.append(T.Part(text=f"프레임 {k}/25"))
                parts.append(T.Part(inline_data=T.Blob(data=png, mime_type="image/png")))
        else:
            parts.append(T.Part(inline_data=T.Blob(data=mp4.read_bytes(), mime_type="video/mp4"),
                                video_metadata=T.VideoMetadata(fps=24)))
        return [T.Content(role="user", parts=parts)]

    def config(self, method):
        T = self.t
        kw = dict(temperature=DEFAULTS["temperature"], thinking_config=T.ThinkingConfig(thinking_budget=DEFAULTS["thinking_budget"]),
                  response_mime_type="application/json", response_schema=SCHEMA)
        if method == "video":
            kw["media_resolution"] = T.MediaResolution.MEDIA_RESOLUTION_HIGH
        return T.GenerateContentConfig(**kw)

    def config_record(self, method):
        return {"model": MODEL, "sdk": self.sdk, "temperature": DEFAULTS["temperature"],
                "thinking_budget": DEFAULTS["thinking_budget"], "response": "application/json + schema(answer enum · reason)",
                "media_resolution": "HIGH" if method == "video" else "지정 안 함(기본)",
                "input": "mp4 inline · video_metadata.fps=24" if method == "video" else "PNG 25장(mp4 디코딩) · 장마다 '프레임 k/25'",
                "price_usd_per_1m": {"input": self.pin, "output": self.pout}}

    def count(self, method, mp4):
        # Gemini API 의 countTokens 는 생성 설정(generation_config)을 받지 않는다(google-genai 1.47.0 이 거부) — contents 만으로 센다.
        # 그래서 영상 방식의 media_resolution HIGH 는 이 값에 반영되지 않을 수 있다. 비용 판단은 방식마다 첫 실측으로 다시 한다.
        r = self.client.models.count_tokens(model=MODEL, contents=self.contents(method, mp4))
        return r.total_tokens

    def cost(self, usage):
        tin = usage.get("prompt_token_count") or 0
        tout = (usage.get("candidates_token_count") or 0) + (usage.get("thoughts_token_count") or 0)
        return tin * self.pin / 1e6 + tout * self.pout / 1e6

    def call(self, method, mp4):
        req = stamp()
        for attempt in range(6):
            try:
                r = self.client.models.generate_content(model=MODEL, contents=self.contents(method, mp4), config=self.config(method))
                break
            except Exception as e:                                   # 429 · 5xx → 기다렸다 다시
                msg = str(e)
                code = getattr(e, "code", None)
                if (code in (429, 500, 503) or "429" in msg or "RESOURCE_EXHAUSTED" in msg) and attempt < 5:
                    time.sleep(min(60, 4 * 2 ** attempt))
                    continue
                raise
        u = r.usage_metadata.model_dump() if r.usage_metadata else {}
        u = {k: v for k, v in u.items() if k in ("prompt_token_count", "candidates_token_count", "thoughts_token_count",
                                                 "total_token_count", "prompt_tokens_details")}
        text = r.text
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            parsed = None
        return {"requested_at": req, "responded_at": stamp(), "text": text, "parsed": parsed, "usage": u,
                "finish_reason": str(r.candidates[0].finish_reason) if r.candidates else None,
                "model_version": getattr(r, "model_version", None)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--cap", type=float, default=8.0, help="Gemini 비용 상한 USD")
    ap.add_argument("--count-only", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    out = Path(os.path.expanduser(a.out))
    fz = check_frozen(out)
    print(f"라벨 얼림 확인 — sha256 {fz['sha256'][:16]}… · {fz['frozen_at']}")
    key = json.loads((out / "key" / "key.json").read_text())
    ids = [c["id"] for c in key["cases"]]
    today = datetime.now().strftime("%Y-%m-%d")
    C = Caller(a.cap, today)
    raw = out / "model" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    ctf = out / "model" / "count_tokens.json"
    if ctf.exists():
        ct = json.loads(ctf.read_text())
    else:
        mp4 = out / "clips" / f"{ids[0]}.mp4"
        ct = {"at": stamp(), "case": ids[0], "tokens": {m: C.count(m, mp4) for m in METHODS}, "output_estimate": OUT_EST,
              "price_usd_per_1m": {"input": C.pin, "output": C.pout}, "config": {m: C.config_record(m) for m in METHODS}}
        ct["tokens_note"] = "countTokens 는 생성 설정 없이 잰 값 — 영상 방식의 media_resolution HIGH 가 반영되지 않았을 수 있다"
        # 영상 위쪽 어림: 문서(media-resolution 표, Gemini 3) high = 프레임당 280 토큰 × 25 + countTokens 값(글 · 기본 해상도 영상 포함)
        ct["video_upper_tokens"] = ct["tokens"]["video"] + 25 * 280
        per = {m: ct["tokens"][m] * C.pin / 1e6 + OUT_EST * C.pout / 1e6 for m in METHODS}
        ct["per_call_usd"] = per
        ct["projected_240_usd"] = round(sum(per[m] * len(ids) * REPS for m in METHODS), 3)
        up = dict(per, video=ct["video_upper_tokens"] * C.pin / 1e6 + OUT_EST * C.pout / 1e6)
        ct["projected_240_upper_usd"] = round(sum(up[m] * len(ids) * REPS for m in METHODS), 3)
        with open(ctf, "x") as fh:
            fh.write(json.dumps(ct, ensure_ascii=False, indent=1) + "\n")
    print(f"countTokens(생성 설정 없이 잰 값): {ct['tokens']} · 240회 예상 ${ct['projected_240_usd']}"
          f" · 영상 high 위쪽 어림(프레임당 280 더함) ${ct['projected_240_upper_usd']} (상한 ${a.cap})")
    print("  영상 방식의 media_resolution HIGH 는 countTokens 에 반영되지 않았을 수 있다 — 방식마다 첫 실측으로 다시 예상한다")
    if ct["projected_240_usd"] > a.cap:
        print("[정지] 예상 비용이 상한을 넘는다 — 부르지 않는다")
        return 2
    if a.count_only:
        return 0
    jobs = [(m, i, k) for m in METHODS for k in range(1, REPS + 1) for i in ids]
    done = {p.name for p in raw.glob("*.json")}
    for p in raw.glob("*.json"):
        C.spent += C.cost(json.loads(p.read_text()).get("usage") or {})
    todo = [j for j in jobs if f"{j[0]}_{j[1]}_r{j[2]}.json" not in done]
    print(f"호출: 전체 {len(jobs)} · 이미 있음 {len(jobs) - len(todo)} · 남음 {len(todo)} · 지금까지 ${C.spent:.3f}")
    fails = out / "model" / "failures.jsonl"
    checked, unit = set(), {}
    stop = threading.Event()

    def run(j):
        m, i, k = j
        if stop.is_set():
            return "skipped"
        try:
            res = C.call(m, out / "clips" / f"{i}.mp4")
        except Exception as e:
            with C.lock, open(fails, "a") as fh:
                fh.write(json.dumps({"at": stamp(), "method": m, "id": i, "rep": k, "error": type(e).__name__,
                                     "message": str(e)[:300]}, ensure_ascii=False) + "\n")
            return "fail"
        res.update(method=m, id=i, rep=k, config=C.config_record(m))
        c = C.cost(res["usage"])
        with C.lock:
            C.spent += c
            if m not in checked:                                       # 방식마다 첫 실측으로 예상을 다시 낸다
                checked.add(m)
                unit[m] = c
                left = {x: sum(1 for y in todo if y[0] == x) - (1 if x in checked else 0) for x in METHODS}
                proj = C.spent + sum(unit.get(x, ct["per_call_usd"][x]) * left[x] for x in METHODS)
                print(f"  {m} 첫 실측 ${c:.4f}/회 · 사용량 {res['usage'].get('prompt_token_count')}/"
                      f"{res['usage'].get('candidates_token_count')}+{res['usage'].get('thoughts_token_count')} · 다시 낸 예상 ${proj:.2f}")
                if proj > a.cap:
                    print("[정지] 실측 기준 예상이 상한을 넘는다 — 남은 호출을 하지 않는다")
                    stop.set()
            if C.spent > a.cap:
                stop.set()
        with open(raw / f"{m}_{i}_r{k}.json", "x") as fh:
            fh.write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        return "ok"

    t0 = time.time()
    # 방식마다 한 건을 먼저 혼자 불러 실측 예상을 낸 뒤 나머지를 동시에 부른다
    firsts = [next(j for j in todo if j[0] == m) for m in METHODS if any(j[0] == m for j in todo)]
    stat = []
    for j in firsts:
        s1 = run(j)
        stat.append(s1)
        if s1 == "fail":                                              # 서버가 설정을 거부하는 등 — 같은 실패를 238번 되풀이하지 않는다
            print(f"[정지] {j[0]} 첫 호출이 실패했다 — 남은 호출을 하지 않는다(model/failures.jsonl)")
            stop.set()
    rest = [j for j in todo if j not in firsts]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for n, s in enumerate(ex.map(run, rest), 1):
            stat.append(s)
            if n % 20 == 0:
                print(f"  {n}/{len(rest)} · ${C.spent:.3f}")
    from collections import Counter
    cnt = Counter(stat)
    summ = {"finished_at": stamp(), "elapsed_s": round(time.time() - t0, 1), "calls": dict(cnt), "spent_usd_est": round(C.spent, 4),
            "files": len(list(raw.glob("*.json")))}
    with open(out / "model" / f"run_{datetime.now():%Y%m%d_%H%M%S}.json", "x") as fh:
        fh.write(json.dumps(summ, ensure_ascii=False, indent=1) + "\n")
    print(f"끝: {dict(cnt)} · 걸린 시간 {summ['elapsed_s']}초 · 비용 어림 ${C.spent:.3f} · 응답 파일 {summ['files']}/240")
    return 0 if not cnt.get("fail") else 1


if __name__ == "__main__":
    sys.exit(main())
