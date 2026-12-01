"""v2 의 두 가지 — ① 보는 판단 자리(1단계가 실행 계획 · 수용 결정을 하면 안 되는 자리) ② 누출 거르기(모델에게 주는 POLICY 에서
평가 사례의 결정 · 결과를 적은 칸 · 문장을 뺀다). 문서 원본은 고치지 않는다 — 거른 글은 사본이다.

① 출처: HANDOFF_DECISIONS 12절 기준 1 · 2 · 3(늘어남에서 규칙이 답하지 않은 자리 — 사람이 재생 화면을 보고 정한다, 등급 "보는 판단")
   · 5절 끝 문장("12절의 보는 판단(늘어남 수용 · S5 구간 · 잇기 대 나누기)은 규칙이 아니다").
   늘어남 수용은 propose 등급이라 승인 화면에 오르는 조치다 — 1단계는 화면을 볼 수 없으므로 계획 · 결정 모두 넘김으로 바꾼다.
   S5(기준 5 · 6)는 advise 등급 — 명령 틀이 없어 실행 단계에 오르지 않으므로 제안으로 둔다(바꾸지 않는다).
② 거르는 것(2026-11-29 v2 설계 보고 b — F1~F7): 12절 "기록 대조" 칸 · 달리기 기록 표와 사용자 추정 문단 · 평가 세트 발 쓸기 수치,
   5절 "출처" 칸, RUNBOOK 5.8 S5 행의 예시 문장, G4 표의 "받아들인 선례" 칸, 늘어남 행의 10/21 구제 문장, 바닥 행의 10/26 결과 문장.
   거를 자리를 못 찾으면 멈춘다(FilterError) — 문서가 바뀌었는데 조용히 덜 거른 글을 주지 않는다.
"""
import json
import re
from pathlib import Path

from .. import rules

VIEW_DETAIL = "보는 판단 자리(12절 기준 1·2·3)"
VIEW_REFUSAL = ("보는 판단 자리 — 규칙이 답하지 않은 G4 늘어남의 수용은 재생 화면을 보고 사람이 정한다(12절 기준 1·2·3). "
                "1단계는 화면을 볼 수 없다 — 넘겨라: decide(type=escalate, args.kind=other, detail 에 기준 번호) 로 본 수치와 사람이 확인할 것을 적는다.")


def is_view_judgment_seat(given):
    return (given or {}).get("handoff") == "G4-edges" and rules.apply(given) is None


def view_judgment_action(given, action):
    """action = {"type", "args"}. G4-edges 인계 · 규칙 없음 · accept(gate 가 edges 이거나 비었음 — 이 인계의 accept 는 edges 뿐)."""
    if not action or action.get("type") != "accept":
        return False
    return (action.get("args") or {}).get("gate") in (None, "edges") and is_view_judgment_seat(given)


OUTSIDE_REFUSAL = "규칙이 답하지 않은 자리다 — 실행 계획 없이 decide 로 제안하거나 넘겨라"
PLAN_WITHOUT_RULE = ("set_role",)          # 규칙 층 밖에서 실행 계획을 받는 조치 — 12절 기준 8(에이전트 제안 · 사람 승인)


def outside_plan(rule_action, action):
    """실행 계획의 일반 조건(v2 마무리, 2026-12-01) — plan 은 ① 규칙 층이 답했거나 ② set_role 일 때만 받는다.
    규칙이 답했는데 다른 조치면 이것이 아니라 '규칙과 다름'(루프가 따로 넘긴다). 보는 판단 자리는 이것의 특수한 경우다."""
    return rule_action is None and (action or {}).get("type") not in PLAN_WITHOUT_RULE


def view_judgment_plan(given, plan_args):
    """plan 도구 인자({type, gate, role}) 판 — 비교 스크립트용."""
    return view_judgment_action(given, {"type": plan_args.get("type"), "args": {"gate": plan_args.get("gate")}})


# ------------------------------------------------------------------ 누출 거르기
class FilterError(Exception):
    pass


SPLIT = re.compile(r"(?<!\\)\|")          # 칸 안의 \| 는 나누지 않는다

# 지울 칸(표의 마지막 칸) — 머리 행으로 표를 찾는다
DROP_LAST_COLUMN = (
    "| 기준 | 내용 | 등급 · 형식 | 기록 대조 |",                 # F1 HANDOFF_DECISIONS 12절
    "| `rule_id` | 조건 (given) | 조치 (label) | 출처 |",       # F3 HANDOFF_DECISIONS 5절
    "| 걸린 것 | 고치는 길(기록) | 받아들인 선례 |",             # F5 RUNBOOK 5.8 G4 표
)
# 지울 문장 → 바꿀 글
SENTENCES = (
    (" 예: 11/23 teacher · student `rise`(구간만), 11/02 walker `get_up`(f42 자세 42프레임 유지).", ""),        # F4
    (" 10/21 가랑이 → 겨드랑이 → 가슴 Collar 로 격리 클립을 구제했다(PROJECT_STATUS 10/21 · 10/22).", ""),      # F6
    ("(10/21 listener 구제는 그때의 결정)", ""),                                                             # F6
    (" — 10/26 실결함 2편과 CHECK 12편을 바닥 정렬판으로 바꿔 98편 바닥 PASS(5.6)", ""),                         # F7
    ("는 평가 세트 발 쓸기 13건이 모두 −0.006~0.044 라", "는"),                                                # F2
)
# 지울 덩어리(시작 줄 ~ 끝 줄 앞) — F2 달리기 기록 표 + 사용자 추정 문단
BLOCKS = (("| 달리기 | 발 쓸기(나쁜 발) | G4 | 결정 | 출처 |", "**권장 이동 속도**"),)

# 남아야 하는 기준 문장 11개 (12절 기준 1~8 · RUNBOOK 5.8 늘어남 · 발 쓸기 행의 고치는 길 · 권장 속도 식)
CRITERIA = (
    "이미 스무딩한 부위가 또 걸리면 사람이 정한다", "Blender 재생 화면을 게임 카메라 거리로 보고", "Collar 스무딩은 정식 단계로 적지 않는다",
    "걷기(walk) → 수용 제안 + 권장 이동 속도 명기", "앞쪽 누운 정지 구간 미검출", "나눠서 내보낸다", "재생성은 비용이 드는 결정이라",
    "역할(role)이 비어 있으면 에이전트가 제안하고 사람이 승인한다", "권장 이동 속도", "리그 경계 스무딩을 한 단계 더한다", "영상을 다시 만든다",
)


def drop_column(text, head):
    """머리 행이 head 인 표에서 마지막 칸을 뺀다. 표는 글 줄(빈 줄도 '|' 도 아닌 줄)이 나올 때까지 —
    HANDOFF_DECISIONS 5절 표는 중간에 빈 줄이 있다."""
    lines = text.split("\n")
    starts = [i for i, l in enumerate(lines) if l.startswith(head)]
    if len(starts) != 1:
        raise FilterError(f"표 머리 행을 {len(starts)}번 찾았다(1번이어야 한다): {head}")
    i = starts[0]
    while i < len(lines) and (lines[i].startswith("|") or not lines[i].strip()):
        if not lines[i].startswith("|"):
            i += 1
            continue
        c = SPLIT.split(lines[i].rstrip())
        if len(c) < 4:
            raise FilterError(f"칸이 모자란 행: {lines[i][:80]}")
        lines[i] = "|".join(c[:-2]) + "|"
        i += 1
    return "\n".join(lines)


def filter_policy(text):
    for old, new in SENTENCES:
        if text.count(old) != 1:
            raise FilterError(f"거를 문장을 {text.count(old)}번 찾았다(1번이어야 한다): {old.strip()[:60]}")
        text = text.replace(old, new)
    for start, end in BLOCKS:
        i, j = text.find(start), text.find(end, max(0, text.find(start)))
        if i < 0 or j < 0 or text.count(start) != 1:
            raise FilterError(f"거를 덩어리를 찾지 못했다: {start[:60]}")
        text = text[:i] + text[j:]
    for head in DROP_LAST_COLUMN:
        text = drop_column(text, head)
    miss = [k for k in CRITERIA if k not in text]
    if miss:
        raise FilterError(f"기준 문장이 사라졌다: {miss}")
    return text


def eval_tokens(repo):
    """평가 세트 · 만든 사례 · heldout 의 사례 id · 클립 이름(캐릭터 뺀 것 포함) · 납품 이름 + 기준 문서가 예로 든 평가 사례의 값."""
    toks = set()
    for f in sorted((Path(repo) / "eval" / "handoff").glob("*/*.json")):
        d = json.loads(f.read_text())
        if "given" not in d:
            continue
        g = d["given"]
        toks |= {g["id"], g["clip"]}
        ch = g.get("character") or g["clip"].split("_")[0]
        rest = g["clip"][len(ch) + 1:] if g["clip"].startswith(ch + "_") else None
        if rest and len(rest) >= 6:
            toks.add(rest)
        da = (d.get("label") or {}).get("delivered_as")
        if da and len(da) >= 6:
            toks.add(da)
    return toks | {"cut 120", "cut 85", "f42", "f0~41", "f53~88", "f86~97", "f121~132", "221 ·", "`get_up`", "`fall_front`",
                   "`fall_back`", "−0.006~0.044", "98편"}
