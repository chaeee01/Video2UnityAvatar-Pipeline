#!/usr/bin/env python3
"""비전 모델 판단 검증 2차 (2026-12-04_b) — 칸(모델 × 예시 유무 × 입력 방식)마다 새 시험지 1회 + 1차 34건 2회.

  GEMINI_API_KEY=… [ANTHROPIC_API_KEY=…] python tools/vlm_check/run_model_b.py --first ~/data_verify_vlm_1204 \\
      --sheet ~/data_verify_vlm_1204/sheet2 --out ~/data_verify_vlm_1204/b [--providers gemini,claude] [--dry-plan]

Gemini 는 ~/.venvs/vlm-check-1204(google-genai 1.47.0), Claude 는 ~/.venvs/vlm-check-1204-claude(anthropic 2.17.0)로 따로 돌린다
(--providers 로 고른다 — 한 번에 한 쪽). 키는 환경 변수만 읽고 출력 · 기록에 남기지 않는다.

멈추는 조건(하나라도 어긋나면 모델을 부르지 않는다):
  · 1차 라벨 · 새 시험지 라벨이 얼려져 있고 sha256 이 맞는가, 예시 파일(b/examples.json)이 있는가.
  · 새 시험지 성립 조건: 사람 첫 답 "티 남" ≥ 15 · "안 남" ≥ 15 (라벨 보기 전에 정한 값).
칸 순서(ORDER): Gemini P1 P2 P3 P5 → 반복 P2 P3 P5 → P6 → P6 반복 · Claude P4a P4b → 반복 → P7 → P7 반복 (반복 = 1차 34건 × 2회, P1 은 1차 3회 사용).
상한(합계, 1차 실행분 포함): Gemini $60 · Claude $120 — 추가 실행 선언 b/extra_run_declaration.md. 칸마다 예상(토큰 어림)으로 먼저 거르고, 첫 호출을 혼자 해 실측 단가로 다시 예상해 넘으면 그 칸을 멈춘다
(그 칸은 '상한으로 뺌' 으로 남는다). 응답 원문은 <out>/raw/<칸>/<묶음>_<id>_r<k>.json, 실패는 <out>/failures.jsonl(채우지 않는다).
gemini-4-neon 이 thinking_budget 을 거부하면(첫 호출 오류에 thinking/budget) thinking 설정을 빼고 모델 기본값으로 다시 한다 — 미리 정한 규칙.
"""
import argparse
import base64
import concurrent.futures as cf
import hashlib
import json
import os
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import instruction as I  # noqa: E402
import prices as P  # noqa: E402
from run_model import frames_png  # noqa: E402

VALID = ("visible", "not_visible", "unsure")
SCHEMA_G = {"type": "OBJECT", "properties": {"answer": {"type": "STRING", "enum": list(VALID)}, "reason": {"type": "STRING"}},
            "required": ["answer", "reason"]}
SCHEMA_C = {"type": "object", "properties": {"answer": {"type": "string", "enum": list(VALID)}, "reason": {"type": "string"}},
            "required": ["answer", "reason"], "additionalProperties": False}
CELLS = [
    {"cell": "P1", "provider": "gemini", "model": "gemini-3.8-flash", "examples": False, "fmt": "video25"},
    {"cell": "P2", "provider": "gemini", "model": "gemini-4-neon", "examples": False, "fmt": "video25"},
    {"cell": "P3", "provider": "gemini", "model": "gemini-3.8-flash", "examples": True, "fmt": "video25"},
    {"cell": "P4a", "provider": "claude", "model": "claude-fable-5-2", "examples": False, "fmt": "frames13"},
    {"cell": "P4b", "provider": "claude", "model": "claude-opus-5-5", "examples": False, "fmt": "frames13"},
    {"cell": "P5", "provider": "gemini", "model": "gemini-3.8-flash", "examples": False, "fmt": "frames13"},
    {"cell": "P6", "provider": "gemini", "model": "gemini-4-neon", "examples": True, "fmt": "video25"},
    {"cell": "P7", "provider": "claude", "model": "claude-opus-5-5", "examples": True, "fmt": "frames13"},
    # 추가 실행(선언 b/extra_run_declaration.md, 2026-12-04 18:39) — 25장. 1차 실행(13장)의 칸과 응답 폴더를 나눈다
    {"cell": "P4a-25", "provider": "claude", "model": "claude-fable-5-2", "examples": False, "fmt": "frames25"},
    {"cell": "P4b-25", "provider": "claude", "model": "claude-opus-5-5", "examples": False, "fmt": "frames25"},
    {"cell": "P5-25", "provider": "gemini", "model": "gemini-3.8-flash", "examples": False, "fmt": "frames25"},
    {"cell": "P7-25", "provider": "claude", "model": "claude-opus-5-5", "examples": True, "fmt": "frames25"},
]
REPEAT_CELLS = ["P2", "P3", "P4a", "P4b", "P5", "P6", "P7", "P4a-25", "P4b-25", "P5-25", "P7-25"]
# 부르는 순서 — 추가 실행 선언(b/extra_run_declaration.md)대로: A · B(25장) 먼저, 그다음 C(1차 실행에서 빠진 칸 · 반복).
# 이미 받은 응답은 건너뛰므로, 1차 실행(13장)에서 끝난 칸은 다시 부르지 않는다.
ORDER = {"gemini": [("P5-25", "sheet2"), ("P5-25", "rep34"),
                    ("P1", "sheet2"), ("P2", "sheet2"), ("P3", "sheet2"), ("P5", "sheet2"),
                    ("P2", "rep34"), ("P3", "rep34"), ("P5", "rep34"), ("P6", "sheet2"), ("P6", "rep34")],
         "claude": [("P4a-25", "sheet2"), ("P4b-25", "sheet2"), ("P4a-25", "rep34"), ("P4b-25", "rep34"),
                    ("P7-25", "sheet2"), ("P7-25", "rep34"),
                    ("P4a", "sheet2"), ("P4b", "sheet2"), ("P7", "sheet2"), ("P4a", "rep34"), ("P4b", "rep34"), ("P7", "rep34")]}
CAPS = {"gemini": 60.0, "claude": 120.0}          # 합계(1차 실행분 포함) — 추가 실행 선언
WORKERS = {"gemini": 4, "claude": 2}
RATE_LIMIT_SKIP = 3                               # 재시도를 다 하고도 속도 제한으로 실패한 호출이 이만큼 이어지면 그 칸을 건너뛴다
MIN_SIDE = 15
# 호출당 어림(입력 토큰, 출력 토큰) — 1차 실측(video 6,841 · PNG 25장 27,957)과 Claude 문서(540×960 = 700 시각 토큰)에서
EST_IN = {("gemini", "video25", False): 6_900, ("gemini", "video25", True): 48_000, ("gemini", "frames13", False): 15_000,
          ("gemini", "frames25", False): 28_500, ("claude", "frames13", False): 10_000, ("claude", "frames25", False): 18_300}
EST_OUT = {"gemini-3.8-flash": 300, "gemini-4-neon": 1_100, "claude-fable-5-2": 800, "claude-opus-5-5": 800}
CLAUDE_MAX_TOKENS = 4096
CLAUDE_EFFORT = "low"


def stamp():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def frozen(d, name):
    fz, lab = d / "labels" / "freeze.json", d / "labels" / name
    if not fz.exists() or not lab.exists():
        raise SystemExit(f"[정지] 라벨이 얼려지지 않았다: {d / 'labels'}")
    f = json.loads(fz.read_text())
    if sha(lab) != f["sha256"]:
        raise SystemExit(f"[정지] 라벨 sha256 이 얼린 값과 다르다: {lab}")
    return f


def first_answers(d, labname):
    lab = json.loads((d / "labels" / labname).read_text())
    dup = {t["no"]: t["dup"] for t in json.loads((d / "key" / "order.json").read_text())["trials"]}
    return {t["id"]: t.get("answer") for t in lab["trials"] if not dup[t["no"]]}


def frames(mp4, fmt):
    f = frames_png(mp4)                          # mp4 디코딩 25장 — 사람이 본 것과 같은 픽셀
    return f if fmt == "frames25" else f[0::2]


class Gemini:
    def __init__(self, fake=False):
        from google import genai
        from google.genai import types
        self.t = types
        self.sdk = f"google-genai {genai.__version__}"
        self.no_thinking = set()
        if fake:
            return
        if os.environ.get("GOOGLE_API_KEY"):
            raise SystemExit("[정지] GOOGLE_API_KEY 도 설정돼 있다 — GEMINI_API_KEY 만 둔다")
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise SystemExit("[정지] 환경 변수 GEMINI_API_KEY 가 없다")
        self.client = genai.Client(api_key=key)

    def media(self, fmt, mp4):
        T = self.t
        if fmt == "video25":
            return [T.Part(inline_data=T.Blob(data=mp4.read_bytes(), mime_type="video/mp4"), video_metadata=T.VideoMetadata(fps=24))]
        out, fr = [], frames(mp4, fmt)
        for k, png in enumerate(fr, 1):
            out += [T.Part(text=f"프레임 {k}/{len(fr)}"), T.Part(inline_data=T.Blob(data=png, mime_type="image/png"))]
        return out

    def contents(self, c, mp4, examples):
        T = self.t
        if not c["examples"]:
            parts = [T.Part(text=I.HUMAN + I.format_text(c["fmt"]))] + self.media(c["fmt"], mp4)   # frames25 = 1차 images 와 글자까지 같다
        else:
            parts = [T.Part(text=I.HUMAN), T.Part(text=I.EXAMPLES_INTRO)]
            for k, (emp4, ans) in enumerate(examples, 1):
                parts += self.media(c["fmt"], emp4) + [T.Part(text=I.EXAMPLE_LABEL.format(k=k, ko=I.KO[ans], en=ans))]
            parts += [T.Part(text=I.TARGET_INTRO)] + self.media(c["fmt"], mp4) + [T.Part(text=I.format_text(c["fmt"]).strip())]
        return [T.Content(role="user", parts=parts)]

    def config(self, c):
        T = self.t
        kw = dict(temperature=0.2, response_mime_type="application/json", response_schema=SCHEMA_G)
        if c["model"] not in self.no_thinking:
            kw["thinking_config"] = T.ThinkingConfig(thinking_budget=1024)
        if c["fmt"] == "video25":
            kw["media_resolution"] = T.MediaResolution.MEDIA_RESOLUTION_HIGH
        return T.GenerateContentConfig(**kw)

    def record(self, c):
        return {"model": c["model"], "sdk": self.sdk, "temperature": 0.2,
                "thinking": "모델 기본(서버가 thinking_budget 거부)" if c["model"] in self.no_thinking else "thinking_budget 1024",
                "media_resolution": "HIGH" if c["fmt"] == "video25" else "지정 안 함(기본)",
                "input": {"video25": "mp4 inline · fps 24", "frames13": "PNG 13장(mp4 디코딩, 한 장 건너) · 장마다 '프레임 k/13'",
                          "frames25": "PNG 25장(mp4 디코딩) · 장마다 '프레임 k/25' — 1차 images 와 같은 입력"}[c["fmt"]],
                "examples": c["examples"], "response": "application/json + schema(answer enum · reason)"}

    def call(self, c, mp4, examples):
        for attempt in range(6):                                   # 429 · 5xx → 기다렸다 다시(1차와 같은 규칙)
            try:
                r = self.client.models.generate_content(model=c["model"], contents=self.contents(c, mp4, examples), config=self.config(c))
                break
            except Exception as e:
                msg, code = str(e), getattr(e, "code", None)
                if (code in (429, 500, 503) or "429" in msg or "RESOURCE_EXHAUSTED" in msg or "UNAVAILABLE" in msg) and attempt < 5:
                    time.sleep(min(60, 4 * 2 ** attempt))
                    continue
                raise
        u = r.usage_metadata.model_dump() if r.usage_metadata else {}
        usage = {k: u.get(k) for k in ("prompt_token_count", "candidates_token_count", "thoughts_token_count", "cached_content_token_count")}
        text = r.text
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            parsed = None
        cst = P.cost(c["model"], usage["prompt_token_count"] or 0,
                     (usage["candidates_token_count"] or 0) + (usage["thoughts_token_count"] or 0))
        return {"text": text, "parsed": parsed, "usage": usage, "cost_usd": cst,
                "stop": str(r.candidates[0].finish_reason) if r.candidates else None, "model_version": getattr(r, "model_version", None)}


class Claude:
    def __init__(self, fake_transport=None):
        import anthropic
        self.a = anthropic
        self.sdk = f"anthropic {anthropic.__version__}"
        if fake_transport is not None:
            import httpx2                       # anthropic 2.x 의 HTTP 클라이언트(시험용 가짜 응답)
            self.client = anthropic.Anthropic(api_key="fake-not-a-key", http_client=httpx2.Client(transport=fake_transport), max_retries=0)
            return
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("[정지] 환경 변수 ANTHROPIC_API_KEY 가 없다 — Claude 칸은 뺀다(--providers gemini)")
        self.client = anthropic.Anthropic(max_retries=0)     # 재시도는 아래 call 이 직접 한다(retry-after 를 따른다)

    @staticmethod
    def media(mp4, fmt="frames25"):
        out, fr = [], frames(mp4, fmt)
        for k, png in enumerate(fr, 1):
            out += [{"type": "text", "text": f"프레임 {k}/{len(fr)}"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.standard_b64encode(png).decode()}}]
        return out

    def blocks(self, c, mp4, examples):
        if not c["examples"]:
            return [{"type": "text", "text": I.HUMAN + I.format_text(c["fmt"])}] + self.media(mp4, c["fmt"])
        b = [{"type": "text", "text": I.HUMAN}, {"type": "text", "text": I.EXAMPLES_INTRO}]
        for k, (emp4, ans) in enumerate(examples, 1):
            b += self.media(emp4, c["fmt"]) + [{"type": "text", "text": I.EXAMPLE_LABEL.format(k=k, ko=I.KO[ans], en=ans)}]
        b[-1]["cache_control"] = {"type": "ephemeral"}     # 지시문 + 예시 6건까지가 매번 같다 — 요금만 줄이고 모델이 받는 내용은 같다
        return b + [{"type": "text", "text": I.TARGET_INTRO}] + self.media(mp4, c["fmt"]) + [{"type": "text", "text": I.format_text(c["fmt"]).strip()}]

    def record(self, c):
        return {"model": c["model"], "sdk": self.sdk, "temperature": "보내지 않음(이 모델들은 sampling 인자를 받지 않는다 — 400)",
                "thinking": f"adaptive(항상 켜짐) · effort {CLAUDE_EFFORT}", "max_tokens": CLAUDE_MAX_TOKENS,
                "input": f"PNG {25 if c['fmt'] == 'frames25' else 13}장(mp4 디코딩{'' if c['fmt'] == 'frames25' else ', 한 장 건너'}) · 장마다 '프레임 k/{25 if c['fmt'] == 'frames25' else 13}'", "examples": c["examples"],
                "cache": "예시까지 prompt cache(5분)" if c["examples"] else "없음",
                "response": "output_config.format json_schema(answer enum · reason)", "fallbacks": "쓰지 않음(다른 모델로 넘어가지 않게)"}

    def call(self, c, mp4, examples):
        blocks = self.blocks(c, mp4, examples)
        for attempt in range(8):                     # 429 · 529 · 5xx → 응답의 retry-after 만큼(없으면 2^n 초, 최대 60초) 기다렸다 다시
            try:
                r = self.client.messages.create(
                    model=c["model"], max_tokens=CLAUDE_MAX_TOKENS, messages=[{"role": "user", "content": blocks}],
                    output_config={"effort": CLAUDE_EFFORT, "format": {"type": "json_schema", "schema": SCHEMA_C}})
                break
            except (self.a.RateLimitError, self.a.InternalServerError, self.a.APIConnectionError) as e:
                if attempt == 7:
                    raise
                resp = getattr(e, "response", None)
                ra = resp.headers.get("retry-after") if resp is not None else None
                try:
                    wait = float(ra) if ra is not None else min(60, 2 ** attempt)
                except ValueError:
                    wait = min(60, 2 ** attempt)
                time.sleep(min(wait, 120))
        u = r.usage
        usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                 "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
                 "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0}
        cst = P.cost(c["model"], usage["input_tokens"], usage["output_tokens"], usage["cache_read_input_tokens"],
                     usage["cache_creation_input_tokens"])
        if r.stop_reason == "refusal":
            raise RuntimeError(f"refusal: {getattr(r, 'stop_details', None)}")
        text = next((b.text for b in r.content if getattr(b, "type", "") == "text"), None)
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            parsed = None
        return {"text": text, "parsed": parsed, "usage": usage, "cost_usd": cst, "stop": r.stop_reason, "model_version": r.model}


def plan(first, sheet, out):
    """(칸 · 묶음 · 사례 목록 · 회차들) 의 순서 목록과 예시."""
    ex = json.loads((out / "examples.json").read_text())
    ans1 = first_answers(first, "vlm_labels_1204.json")
    examples = [(first / "clips" / f"{i}.mp4", ans1[i]) for i in ex["prompt_order"]]
    key1 = [c["id"] for c in json.loads((first / "key" / "key.json").read_text())["cases"]]
    rep_ids = [i for i in key1 if i not in ex["excluded_from_scoring"]]
    sheet_ids = [c["id"] for c in json.loads((sheet / "key" / "key.json").read_text())["cases"]]
    cell = {c["cell"]: c for c in CELLS}
    sets = {"sheet2": ([(sheet / "clips" / f"{i}.mp4", i) for i in sheet_ids], [1]),
            "rep34": ([(first / "clips" / f"{i}.mp4", i) for i in rep_ids], [1, 2])}
    groups = [(cell[n], s) + sets[s] for prov in ("gemini", "claude") for n, s in ORDER[prov]]
    return groups, examples, ex


def est_unit(c):
    if c["provider"] == "claude" and c["examples"]:          # 지시문 + 예시 6건은 캐시 읽기, 시험 건만 기본 입력
        one = EST_IN[("claude", c["fmt"], False)]
        return P.cost(c["model"], one, EST_OUT[c["model"]], cache_read=6 * one)
    return P.cost(c["model"], EST_IN[(c["provider"], c["fmt"], c["examples"])], EST_OUT[c["model"]])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--first", required=True)
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--providers", default="gemini", help="gemini 또는 claude (가상 환경이 달라 한 번에 한 쪽)")
    ap.add_argument("--workers", type=int, default=None, help="동시 실행 수(기본 Gemini 4 · Claude 2)")
    ap.add_argument("--gemini-cap", type=float, default=60.0, help="Gemini 상한 USD(합계, 1차 실행분 포함)")
    ap.add_argument("--dry-plan", action="store_true", help="호출 없이 칸별 호출 수 · 어림 비용만")
    a = ap.parse_args()
    first, sheet, out = (Path(os.path.expanduser(x)) for x in (a.first, a.sheet, a.out))
    provs = [p.strip() for p in a.providers.split(",") if p.strip()]
    CAPS["gemini"] = a.gemini_cap
    groups, examples, ex = plan(first, sheet, out)
    if a.dry_plan:
        tot = Counter()
        for c, s, items, reps in groups:
            n = len(items) * len(reps)
            u = est_unit(c)
            tot[c["provider"]] += u * n
            print(f"{c['cell']:4} {s:6} {c['model']:18} {'예시' if c['examples'] else '없음'} {c['fmt']:8} {n:4}회 × ${u:.4f} = ${u * n:.2f}")
        print("합계(어림, 상한 무시):", {k: round(v, 2) for k, v in tot.items()}, "· 상한", CAPS)
        return 0
    f1 = frozen(first, "vlm_labels_1204.json")
    f2 = frozen(sheet, "vlm_labels_1204_sheet2.json")
    a2 = Counter(first_answers(sheet, "vlm_labels_1204_sheet2.json").values())
    print(f"라벨 얼림 확인 — 1차 {f1['sha256'][:12]}… · 새 시험지 {f2['sha256'][:12]}… (티 남 {a2['visible']} · 안 남 {a2['not_visible']} · 모르겠음 {a2['unsure']})")
    if a2["visible"] < MIN_SIDE or a2["not_visible"] < MIN_SIDE:
        raise SystemExit(f"[정지] 성립 조건 미달(각 {MIN_SIDE}건 이상) — 모델을 부르지 않는다. 1차 34건 기준 원래 계획으로 돌아간다")
    callers = {}
    if "gemini" in provs:
        callers["gemini"] = Gemini()
    if "claude" in provs:
        callers["claude"] = Claude()
    raw, fails = out / "raw", out / "failures.jsonl"
    spent = Counter()
    for p in raw.glob("*/*.json"):                          # 이어 돌리기 — 이미 쓴 비용
        r = json.loads(p.read_text())
        spent[r["provider"]] += r.get("cost_usd") or 0
    lock, log = threading.Lock(), []
    t0 = time.time()
    for c, sname, items, reps in groups:
        if c["provider"] not in callers:
            log.append({"cell": c["cell"], "set": sname, "status": "이번 실행에서 부르지 않음(공급자 선택)"})
            continue
        C, prov = callers[c["provider"]], c["provider"]
        d = raw / c["cell"]
        d.mkdir(parents=True, exist_ok=True)
        jobs = [(mp4, i, k) for k in reps for mp4, i in items if not (d / f"{sname}_{i}_r{k}.json").exists()]
        if not jobs:
            log.append({"cell": c["cell"], "set": sname, "status": "이미 다 있음"})
            continue
        u = est_unit(c)
        if spent[prov] + u * len(jobs) > CAPS[prov]:
            msg = f"상한으로 뺌(어림 ${u * len(jobs):.2f} + 지금까지 ${spent[prov]:.2f} > ${CAPS[prov]})"
            print(f"[{c['cell']} {sname}] {msg}")
            log.append({"cell": c["cell"], "set": sname, "status": msg, "calls": 0})
            continue
        stop = threading.Event()
        rl = {"run": 0, "msg": None}

        def run(job, c=c, C=C, d=d, sname=sname, prov=prov, stop=stop):
            mp4, i, k = job
            if stop.is_set():
                return "skipped"
            req = stamp()
            try:
                res = C.call(c, mp4, examples)
            except Exception as e:
                limited = "RateLimit" in type(e).__name__ or "429" in str(e) or "rate_limit" in str(e).lower() or "RESOURCE_EXHAUSTED" in str(e)
                with lock:
                    rl["run"] = rl["run"] + 1 if limited else 0
                    if limited:
                        rl["msg"] = f"{type(e).__name__}: {str(e)[:200]}"
                    if rl["run"] >= RATE_LIMIT_SKIP:
                        stop.set()
                with lock, open(fails, "a") as fh:
                    fh.write(json.dumps({"at": stamp(), "cell": c["cell"], "set": sname, "id": i, "rep": k, "model": c["model"],
                                         "error": type(e).__name__, "message": str(e)[:400]}, ensure_ascii=False) + "\n")
                return ("fail", str(e))
            res.update(cell=c["cell"], set=sname, id=i, rep=k, provider=prov, requested_at=req, responded_at=stamp(), config=C.record(c))
            with lock:
                rl["run"] = 0
                spent[prov] += res["cost_usd"]
                if spent[prov] > CAPS[prov]:
                    stop.set()
            with open(d / f"{sname}_{i}_r{k}.json", "x") as fh:
                fh.write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
            return "ok"

        s1 = run(jobs[0])
        if isinstance(s1, tuple) and c["provider"] == "gemini" and c["model"] not in C.no_thinking and \
                any(w in s1[1].lower() for w in ("thinking", "budget")):
            print(f"[{c['cell']}] 서버가 thinking_budget 을 거부 — 미리 정한 규칙대로 thinking 설정을 빼고 다시: {s1[1][:160]}")
            C.no_thinking.add(c["model"])
            s1 = run(jobs[0])
        if s1 != "ok":
            print(f"[정지] {c['cell']} {sname} 첫 호출 실패 — 이 칸을 멈춘다: {s1[1][:200] if isinstance(s1, tuple) else s1}")
            log.append({"cell": c["cell"], "set": sname, "status": "첫 호출 실패로 멈춤 — " + (s1[1][:300] if isinstance(s1, tuple) else str(s1)), "calls": 1})
            continue
        fr = json.loads((d / f"{sname}_{jobs[0][1]}_r{jobs[0][2]}.json").read_text())
        first_cost = fr["cost_usd"]
        unit = first_cost
        if prov == "claude" and fr["usage"].get("cache_creation_input_tokens"):
            # 첫 호출은 예시를 캐시에 쓰는 값(1.25배)이다 — 둘째부터는 캐시 읽기이므로 그 값으로 예상한다(2026-12-04 1차 실행의 P7 이 이 때문에 잘못 멈췄다)
            u = fr["usage"]
            unit = P.cost(c["model"], u["input_tokens"], u["output_tokens"],
                          cache_read=u["cache_read_input_tokens"] + u["cache_creation_input_tokens"])
        proj = spent[prov] + unit * (len(jobs) - 1)
        print(f"[{c['cell']} {sname}] 첫 실측 ${first_cost:.4f}/회" + (f"(캐시 쓰기 포함 — 예상 단가 ${unit:.4f})" if unit != first_cost else "")
              + f" · 남은 {len(jobs) - 1}회 예상 → {prov} 합계 ${proj:.2f} (상한 ${CAPS[prov]})")
        if proj > CAPS[prov]:
            print(f"[{c['cell']} {sname}] 상한을 넘는다 — 이 칸을 멈춘다(1회만 부름)")
            log.append({"cell": c["cell"], "set": sname, "status": "첫 실측 뒤 상한으로 멈춤", "calls": 1})
            continue
        st = Counter(["ok"])
        with cf.ThreadPoolExecutor(a.workers or WORKERS[prov]) as exr:
            for s in exr.map(run, jobs[1:]):
                st["fail" if isinstance(s, tuple) else s] += 1
        print(f"[{c['cell']} {sname}] 끝 {dict(st)} · {prov} 누적 ${spent[prov]:.2f}")
        if rl["run"] >= RATE_LIMIT_SKIP:
            why = f"속도 제한으로 건너뜀(이어진 실패 {rl['run']}회) — {rl['msg']}"
        else:
            why = "상한 도달로 중단" if stop.is_set() else "끝"
        print(f"[{c['cell']} {sname}] {why}")
        log.append({"cell": c["cell"], "set": sname, "status": why, "calls": dict(st)})
    summ = {"finished_at": stamp(), "elapsed_s": round(time.time() - t0, 1), "providers": provs, "spent_usd": dict(spent),
            "caps": CAPS, "cells": log, "examples_sha256": sha(out / "examples.json")}
    with open(out / f"run_{'_'.join(provs)}_{datetime.now():%Y%m%d_%H%M%S}.json", "x") as fh:
        fh.write(json.dumps(summ, ensure_ascii=False, indent=1) + "\n")
    print(f"끝: {provs} · 걸린 시간 {summ['elapsed_s']}초 · 비용 어림 {dict((k, round(v, 3)) for k, v in spent.items())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
