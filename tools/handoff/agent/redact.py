"""도구 출력 · 기록에서 가리는 것 — 키 · 키 모양 · 개인 절대 경로 · 금지 문자열(평가 세트 시험과 같은 목록 + 키 모양).

가린 자리에는 "[가림: …]" 을 남기고, 무엇을 가렸는지 notes 로 돌려준다(조용히 지우지 않는다).
"""
import os
import re

KEY_PATTERN = r"AIza[0-9A-Za-z_\-]{35}"            # Google API 키 모양 (auth key 의 모양은 문서에서 확인하지 못했다 — 실제 값도 가린다)
# tests/test_handoff_cases.py FORBIDDEN_TEXT 와 같은 목록 (시험이 대조한다) — 경로 두 개는 아래에서 경로 단위로 가린다
FORBIDDEN_TEXT = [r"/Users/", r"/home/", r"xlsx_sha256", r"\.xlsx", r"엑셀", r"시트 원문",
                  r"[0-9.]+\s*유닛\s*/\s*(s|초)", r"[0-9.]+\s*m/s", r"목표\s*(walk|run)", KEY_PATTERN]
PATH_RE = re.compile(r"/(?:Users|home)/[^\s\"'`,)\]}]*")
SECRET_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
CAP = 16000


class Redactor:
    def __init__(self, roots=None, secrets=None):
        """roots: {이름: 절대 경로} — 그 경로는 '<이름>/…' 로 바꾼다. secrets: 그대로 나오면 안 되는 값(기본: 키 환경 변수)."""
        pairs = []
        for n, ps in (roots or {}).items():
            for p in (ps if isinstance(ps, (list, tuple)) else [ps]):
                pairs.append((n, str(p).rstrip("/")))
        self.roots = sorted(set(pairs), key=lambda t: -len(t[1]))
        env = [os.environ.get(k) for k in SECRET_ENV]
        self.secrets = [s for s in list(secrets or []) + env if s and len(s) >= 8]

    def text(self, s, notes):
        for v in self.secrets:
            if v in s:
                s = s.replace(v, "[가림: 키]")
                notes.add("키 값")
        if re.search(KEY_PATTERN, s):
            s = re.sub(KEY_PATTERN, "[가림: 키 모양]", s)
            notes.add("키 모양 문자열")
        for name, root in self.roots:
            if root in s:
                s = s.replace(root, f"<{name}>")
        if PATH_RE.search(s):
            s = PATH_RE.sub("[가림: 개인 경로]", s)
            notes.add("개인 절대 경로")
        for pat in FORBIDDEN_TEXT[2:-1]:
            if re.search(pat, s):
                notes.add(f"금지 문자열 {pat}")
                return f"[가림: 금지 문자열 — {pat}]"
        if len(s) > CAP:
            s = s[:CAP] + f"…[잘림: {len(s) - CAP}자]"
            notes.add("길이 상한")
        return s

    def obj(self, o, notes=None):
        """dict · list · str 을 재귀로 가린다 → (가린 값, notes 목록)."""
        top = notes is None
        notes = set() if top else notes
        if isinstance(o, str):
            out = self.text(o, notes)
        elif isinstance(o, dict):
            out = {self.text(str(k), notes) if isinstance(k, str) else k: self.obj(v, notes)[0] for k, v in o.items()}
        elif isinstance(o, (list, tuple)):
            out = [self.obj(v, notes)[0] for v in o]
        else:
            out = o
        return out, sorted(notes)


def leaks(text, secrets=()):
    """시험용 — 남으면 안 되는 것이 text 에 있는가 (키 값 · 키 모양 · 개인 경로)."""
    found = [s for s in secrets if s and s in text]
    if re.search(KEY_PATTERN, text):
        found.append("키 모양")
    if PATH_RE.search(text):
        found.append("개인 경로")
    return found
