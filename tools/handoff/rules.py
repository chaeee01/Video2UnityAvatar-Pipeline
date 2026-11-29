"""규칙 층 — docs/HANDOFF_DECISIONS.md 5절 표를 코드로. 해당하면 예측, 아니면 None("해당 없음").

규칙에 없는 것은 답하지 않는다(추측 금지). 필요한 칸이 null 이면(확인 불가) 해당 없음이다.
규칙을 늘릴 때는 RUNBOOK 의 줄을 출처로 5절 표에 먼저 넣는다 — 시험이 표의 rule_id 와 RULES 를 대조한다.
"""
from .predict import prediction
from .view import is_view, view


def _ground_check_rebake(g):
    """G4 ground 가 CHECK 이고 그 판이 바닥 정렬 전 → rebake_ground_align (RUNBOOK 5.8 "G4 따라 하기" 바닥 행)."""
    # 인계 종류 G4-ground = 바닥 부분이 CHECK (G4 바닥에는 FAIL 이 없다 — RUNBOOK 972)
    if g.get("handoff") != "G4-ground":
        return None
    if g.get("ground_align") is not False:      # True(이미 정렬) · None(확인 불가) 은 해당 없음
        return None
    return prediction("rebake_ground_align", {}, reason="G4 바닥 CHECK 이고 바닥 정렬 전 판 — RUNBOOK 5.8 바닥 행",
                      basis=["rule:ground-check-rebake", "handoff", "ground_align"])


# 5-4b 단계의 본 쌍 — RUNBOOK 5-4b 의 명령 줄에 있는 것만 (Collar 쌍은 RUNBOOK 에 줄이 없어 넣지 않는다 — 해당 없음)
SEAM_STAGE_PAIRS = {
    frozenset(("L_Hip", "R_Hip")): "crotch",                                   # RUNBOOK 738 (--pairs L_Hip:R_Hip)
    frozenset(("L_Shoulder", "Spine1")): "armpit", frozenset(("L_Shoulder", "Spine2")): "armpit",   # RUNBOOK 742
    frozenset(("R_Shoulder", "Spine1")): "armpit", frozenset(("R_Shoulder", "Spine2")): "armpit",
}


def _edges_unsmoothed_seam(g):
    """G4 늘어남 CHECK · 최악 프레임의 최다 본 쌍이 5-4b 단계의 본 쌍 · 그 단계가 리그에 없음 → seam_smooth (그 단계).
    RUNBOOK 5.8 "G4 따라 하기" 늘어남 행 — "리그 경계 스무딩을 한 단계 더한다". 새 리그를 만드는 일이라 advise 등급, 제안만 한다."""
    # 인계 종류 G4-edges = 늘어남 부분이 CHECK (늘어남에는 FAIL 이 없다 — RUNBOOK 970)
    if g.get("handoff") != "G4-edges" or not g.get("top_pairs"):
        return None
    tp = g["top_pairs"]
    if any(v is None for v in tp.values()):     # 개수 없는 측정 — 최다 쌍을 정할 수 없다
        return None
    top = max(tp, key=tp.get)
    stage = SEAM_STAGE_PAIRS.get(frozenset(top.split("|")))
    done = g.get("rig_seam_smooth")
    if stage is None or done is None or stage in done:      # 5-4b 에 줄이 없는 쌍 · 리그 기록 확인 불가 · 이미 한 단계
        return None
    return prediction("seam_smooth", {"stage": stage},
                      reason=f"늘어남 최다 본 쌍 {top} 은 5-4b {stage} 단계의 쌍이고 그 리그에 {stage} 스무딩이 없다 — RUNBOOK 5.8 늘어남 행",
                      basis=["rule:edges-unsmoothed-seam", "top_pairs", "rig_seam_smooth"])


# 발 쓸기 등급 — RUNBOOK 5.8 발 쓸기 행 "나쁜 발 기준 PASS ≤ −0.45, FAIL > −0.20" (= scripts/g4_rules.py SWEEP_PASS · SWEEP_FAIL,
# 시험이 대조한다). 보여 줄 칸에 등급 칸이 없어 나쁜 발 값(worst)에서 같은 기준으로 다시 가른다 — 새 기준값이 아니다.
SWEEP_PASS, SWEEP_FAIL = -0.45, -0.20
SPEED_NOTE = "권장 이동 속도 = |발 쓸기| × 캐릭터 키 × 리그 비율(머리–발목 ÷ 전체 키) — 캐릭터 키(게임팀 · 기획 값) 필요"


def _sweep_grade(g):
    w = g.get("worst")
    if w is None:
        return None
    return "PASS" if w <= SWEEP_PASS else ("CHECK" if w <= SWEEP_FAIL else "FAIL")


def _walk_sweep_accept(g):
    """걷기 · role = move · 발 쓸기 CHECK · FAIL → accept{sweep} 제안 + 권장 이동 속도 (사람이 정한 기준 4, 2026-11-29).
    클립 종류는 이름으로만 정한다(보여 줄 칸 clip_kind — 역할표에 종류 필드가 없다)."""
    if g.get("handoff") != "G4-sweep" or g.get("role") != "move" or g.get("clip_kind") != "walk":
        return None
    grade = _sweep_grade(g)
    if grade not in ("CHECK", "FAIL"):
        return None
    return prediction("accept", {"gate": "sweep"},
                      reason=f"걷기 · 이동용 · 발 쓸기 {grade}({g['worst']}) — 수용을 제안한다(Unity 이동 속도로 맞춘다). {SPEED_NOTE}",
                      basis=["rule:walk-sweep-accept", "handoff", "role", "clip_kind", "worst"])


def _run_sweep_by_verdict(g):
    """달리기 · role = move — 발 쓸기 CHECK → accept{sweep} 제안 + 권장 이동 속도, FAIL → 수용하지 않고 사람에게
    (재생성 / set_role inplace / 이식 중 사람이 정한다). G4 의 기존 등급만 쓴다(사람이 정한 기준 4, 2026-11-29 사용자 확인)."""
    if g.get("handoff") != "G4-sweep" or g.get("role") != "move" or g.get("clip_kind") != "run":
        return None
    grade = _sweep_grade(g)
    if grade == "CHECK":
        return prediction("accept", {"gate": "sweep"},
                          reason=f"달리기 · 이동용 · 발 쓸기 CHECK({g['worst']}) — 수용을 제안한다. {SPEED_NOTE}",
                          basis=["rule:run-sweep-by-verdict", "handoff", "role", "clip_kind", "worst"])
    if grade == "FAIL":
        return prediction("escalate", {"kind": "other", "detail": "기준 4 — 달리기 발 쓸기 FAIL: 재생성 / set_role(inplace) / 이식(reroute)"},
                          reason=f"달리기 · 이동용 · 발 쓸기 FAIL({g['worst']}) — 수용하지 않는다. 재생성 · 역할 inplace · 이식 중 사람이 정한다",
                          basis=["rule:run-sweep-by-verdict", "handoff", "role", "clip_kind", "worst"])
    return None


RULES = {"ground-check-rebake": _ground_check_rebake, "edges-unsmoothed-seam": _edges_unsmoothed_seam,
         "walk-sweep-accept": _walk_sweep_accept, "run-sweep-by-verdict": _run_sweep_by_verdict}


def apply(given):
    """given(평가 세트 · live 묶음) 또는 이미 좁힌 보여 줄 칸(view) → 예측 | None."""
    g = given if is_view(given) else view(given)
    for _rid, f in RULES.items():
        out = f(g)
        if out is not None:
            return out
    return None
