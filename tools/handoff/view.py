"""보여 줄 칸 — 예측기(규칙 층 · 비교 기준 · LLM 에이전트)에게 넘기기 전에 given 을 좁히고 공통 이름으로 맞춘다.

평가 세트 파일의 given 은 줄이지 않는다(원본 보존). 칸은 기준 문서(RUNBOOK)에 조치 선택의 근거 줄이 있는 것만이다 —
줄을 댈 수 없는 칸(date · frames · source 경로 · character · edges · sweep 의 ground_align · 판정 문구)은 넣지 않는다.
판정 파일의 모양(G4 판정 · G4 이전 측정)에 따라 같은 수치의 경로가 다르다 — 여기서 같은 이름으로 맞춘다(경로가 모양을 드러내지 않게).
칸 · 근거 줄 표는 docs/HANDOFF_DECISIONS.md 10절과 같다(tests/test_handoff_score.py 가 대조한다). 0.5단계(2026-11-29).
"""
import re

# 칸 → 근거 줄 (RUNBOOK, main 기준). 10절 표와 같아야 한다.
FIELDS = {
    "G4-edges": {
        "max10": "RUNBOOK 970 · 1081 — 0.10 넘게 늘어난 엣지 수(프레임별 최대)",
        "longest": "RUNBOOK 970 · 1081 — 최장 엣지",
        "top_pairs": "RUNBOOK 1081 · 738 · 742 — 최악 프레임의 본 쌍(어느 경계 · 어느 5-4b 단계)",
        "rig_seam_smooth": "RUNBOOK 1081 — 리그에 이미 한 경계 스무딩 단계(한 단계 더한다)",
    },
    "G4-sweep": {
        "worst": "RUNBOOK 971 · 1082 — 나쁜 발 기준 전방 속도(H/초)",
        "L": "RUNBOOK 971 — 왼발",
        "R": "RUNBOOK 971 — 오른발",
        "role": "RUNBOOK 971 · 974–975 · 1082 — move 클립만 판정, 제자리 연출용이면 inplace",
        "clip_kind": "RUNBOOK 91(0-A) — 달리기 러닝머신 문장, walk 는 미달 (1082 는 run_reach 도 수용 — 주의)",
    },
    "G4-ground": {
        "ground_align": "RUNBOOK 1083 — 바닥 정렬 전인가",
    },
    "S5": {
        "coverage": "RUNBOOK 911 · 1058 — 고른 트랙 ÷ 클립 프레임 수",
        "tracks": "RUNBOOK 911 · 1058 — 트랙별 길이(트랙이 갈렸는가)",
        "chosen_frames": "RUNBOOK 911 — 고른 트랙의 길이",
        "frames_expected": "RUNBOOK 911 — 클립 프레임 수",
        "gaps": "RUNBOOK 911 — 트랙 안 프레임 건너뜀",
        "stitched": "RUNBOOK 846 — 잇기를 거부했는가",
        "seams": "RUNBOOK 846 · 852–856 — 이음매(앞 · 뒤 프레임, 공백, 튐)",
    },
}
CLIP_KIND = re.compile(r"(?<![a-z])(walk|run)(?![a-z])")


def _edges(g):
    s = g.get("situation") or {}
    e = (s.get("parts") or {}).get("edges") or s.get("metrics") or {}
    pairs = e.get("top_pairs") if "top_pairs" in e else e.get("top10_at_f_max10")
    if isinstance(pairs, list):                    # 개수 없이 이름만 남은 측정
        pairs = {p: None for p in pairs}
    rr = (g.get("context") or {}).get("rig_repairs")
    return {"max10": e.get("max10"), "longest": e.get("longest"), "top_pairs": pairs or None,
            "rig_seam_smooth": None if rr is None else rr.get("seam_smooth")}


def _sweep(g):
    s = g.get("situation") or {}
    p = (s.get("parts") or {}).get("sweep")
    if p:
        worst, L, R = p.get("worst"), p.get("L"), p.get("R")
    else:                                          # G4 이전 footslide — 같은 양(골반 기준 전방 속도 중앙값)
        f = (s.get("metrics") or {}).get("feet") or {}
        L = (f.get("L") or {}).get("sweep_fwd_rel_pelvis_H_per_s_med")
        R = (f.get("R") or {}).get("sweep_fwd_rel_pelvis_H_per_s_med")
        both = [v for v in (L, R) if v is not None]
        worst = max(both) if both else None        # 나쁜 발 = 덜 음수인 쪽 (gate_g4 의 worst 와 같은 정의)
    m = CLIP_KIND.search(g.get("clip") or "")
    return {"worst": worst, "L": L, "R": R, "role": (g.get("context") or {}).get("role"),
            "clip_kind": m.group(1) if m else None}


def _ground(g):
    return {"ground_align": (g.get("context") or {}).get("ground_align")}


def _s5(g):
    s = g.get("situation") or {}
    m = s.get("metrics") or {}
    st = s.get("stitch")
    return {"coverage": m.get("coverage"), "tracks": m.get("tracks"), "chosen_frames": m.get("chosen_frames"),
            "frames_expected": m.get("frames_expected"), "gaps": m.get("gaps"),
            "stitched": None if st is None else st.get("stitched"),
            "seams": None if st is None else [{k: x.get(k) for k in ("after", "before", "gap", "jump")}
                                              for x in st.get("seams") or []]}


_BUILD = {"G4-edges": _edges, "G4-sweep": _sweep, "G4-ground": _ground, "S5": _s5}


def view(given):
    """given → {"handoff", "id", <보여 줄 칸>}. id 는 채점 대응용 — 예측기는 쓰지 않는다(지름길 점검에서도 후보가 아니다)."""
    h = given["handoff"]
    out = {"handoff": h, "id": given["id"]}
    if h in _BUILD:
        v = _BUILD[h](given)
        assert list(v) == list(FIELDS[h]), (h, list(v))
        out.update(v)
    return out


def is_view(x):
    return "situation" not in x and "handoff" in x
