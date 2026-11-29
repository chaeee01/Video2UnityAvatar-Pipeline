"""Gemini 어댑터 — google-genai(requirements-agent.txt, 1.47.0 고정). CI 는 이 모듈을 import 하지 않는다(가짜 모델).

키: 환경 변수 GEMINI_API_KEY 만 읽어 genai.Client(api_key=…) 에 넘긴다. .env 를 읽지 않는다. GOOGLE_API_KEY 도 설정돼 있으면
거부한다(문서 원문 "If both are set, GOOGLE_API_KEY takes precedence" — 어느 키가 쓰였는지 헷갈리지 않게). 키 값은 어디에도 쓰지 않는다.

설정(결과 파일에 그대로 남긴다 — 판끼리 비교할 때 같아야 한다):
  temperature 0.2  — 같은 사례에 같은 답이 나오게 낮게(흔들림 확인은 같은 설정으로 여러 번). 0 은 쓰지 않았다(아래 첫 호출 확인 항목).
  thinking_budget 1024 — thinking 은 출력으로 과금된다(가격표). 인계 하나의 출력 상한 20k 안에서 턴 8회를 감당하는 값.
  tool_choice ANY — 매 턴 도구를 부른다(최종 결정도 decide 도구). 자동 함수 호출은 끈다(실행은 이 루프가 한다).
  재시도 없음 — http_options 의 retry_options 를 주지 않는다(SDK 1.47.0 기본 = stop_after_attempt(1)). 오류는 루프가 넘김으로 끝낸다.
"""
import os

from . import pricing

DEFAULTS = {"temperature": 0.2, "thinking_budget": 1024, "tool_choice": "ANY"}


class KeyError_(RuntimeError):
    pass


def read_key():
    k = os.environ.get("GEMINI_API_KEY")
    if os.environ.get("GOOGLE_API_KEY"):
        raise KeyError_("GOOGLE_API_KEY 도 설정돼 있다 — 하나만 둔다(unset GOOGLE_API_KEY). 키 값은 출력하지 않는다")
    if not k:
        raise KeyError_("환경 변수 GEMINI_API_KEY 가 없다 — docs/HANDOFF_AGENT.md 사용법 2")
    return k


class GeminiModel:
    def __init__(self, model_id, temperature=DEFAULTS["temperature"], thinking_budget=DEFAULTS["thinking_budget"],
                 tool_choice=DEFAULTS["tool_choice"]):
        if model_id not in pricing.PRICES:             # 단가 표에 없으면 금액 상한을 못 건다
            raise KeyError_(f"단가 표에 없는 모델: {model_id} (tools/handoff/agent/pricing.py)")
        key = read_key()                               # SDK 를 읽기 전에 — 키 문제는 SDK 없이도 알린다
        from google import genai
        from google.genai import types
        self.genai, self.types = genai, types
        self.name = model_id
        self.temperature, self.thinking_budget, self.tool_choice = temperature, thinking_budget, tool_choice
        self.client = genai.Client(api_key=key)
        del key
        self._contents = []                            # 모델 응답 Content 원본 보존(thought_signature 포함)
        self._seen = 0

    def price(self, day):
        return pricing.price(self.name, day)

    def config(self):
        return {"model": self.name, "sdk": f"google-genai {self.genai.__version__}", "temperature": self.temperature,
                "thinking": {"thinking_budget": self.thinking_budget}, "tool_choice": self.tool_choice,
                "automatic_function_calling": "disabled", "price_checked": pricing.CHECKED}

    def _decls(self, decls):
        t = self.types
        return [t.Tool(function_declarations=[t.FunctionDeclaration(name=d["name"], description=d["description"],
                                                                     parameters_json_schema=d["parameters"]) for d in decls])]

    def _sync(self, history):
        t = self.types
        for h in history[self._seen:]:
            if h["role"] == "user":
                self._contents.append(t.Content(role="user", parts=[t.Part.from_text(text=h["text"])]))
            elif h["role"] == "tool":
                # 함수 응답은 role "user" — API 참조 Content.role "Must be either 'user' or 'model'."
                # (https://aistudio.google.com/api-reference/caching, 2026-11-29 조회). SDK README 예제의 role='tool' 은 400 으로 거부됐다.
                self._contents.append(t.Content(role="user", parts=[t.Part.from_function_response(
                    name=h["name"], response={"result": h["result"]})]))
            # model 턴은 generate 가 원본 Content 를 이미 넣었다
        self._seen = len(history)

    def generate(self, system, history, decls):
        t = self.types
        self._sync(history)
        cfg = t.GenerateContentConfig(
            system_instruction=system, temperature=self.temperature, tools=self._decls(decls),
            tool_config=t.ToolConfig(function_calling_config=t.FunctionCallingConfig(mode=self.tool_choice)),
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=t.ThinkingConfig(thinking_budget=self.thinking_budget))
        r = self.client.models.generate_content(model=self.name, contents=self._contents, config=cfg)
        cand = r.candidates[0].content if r.candidates else None
        if cand is not None:
            self._contents.append(cand)
        self._seen = len(history) + 1                  # 이 응답이 history 에 model 턴으로 들어간다
        calls = [{"name": fc.name, "args": dict(fc.args or {}), "id": fc.id} for fc in (r.function_calls or [])]
        um = r.usage_metadata
        usage = {"input_tokens": (um.prompt_token_count or 0) + (um.tool_use_prompt_token_count or 0),
                 "output_tokens": (um.candidates_token_count or 0) + (um.thoughts_token_count or 0),
                 "thoughts_tokens": um.thoughts_token_count} if um else {}     # None = 미보고(금액은 보고된 값만)
        text = "".join(p.text for p in (cand.parts or []) if getattr(p, "text", None) and not getattr(p, "thought", False)) if cand else None
        return {"calls": calls, "text": text or None, "usage": usage}
