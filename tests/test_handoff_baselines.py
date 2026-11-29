#!/usr/bin/env python3
"""인계 처리 에이전트 0단계 — 비교 기준(LLM 없음)의 점수를 고정값으로 대조하는 회귀 시험.

  python3 tests/test_handoff_baselines.py

평가 세트(eval/handoff/cases)가 바뀌면 이 시험이 먼저 실패한다. 그때는 숫자를 고치기 전에
eval/handoff/results/baselines.md 를 다시 만들고(python3 tools/eval/score_handoff.py), 설계안 · 문서의 수치와 함께 고친다.
값: (건수, type 일치, 조치 일치, 묶음 수, 묶음 평균(소수 4자리), 묶음 전부 맞음, 위험, 넘김 맞음 · 불필요 · 놓침)
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
from eval import score_handoff as S      # noqa: E402

EXPECTED = {
    # 2026-11-29 사람이 정한 기준 반영 값 (cases 52 · constructed 8, 규칙 4종 — walk-sweep-accept · run-sweep-by-verdict 추가, 행동 set_role).
    # 표 = eval/handoff/results/baselines.md
    ('규칙만', 'G2r'): (2, 1, 0, 2, 0.0, 0, 0, 1, 1, 0),
    ('규칙만', 'G4-edges'): (17, 10, 10, 6, 0.5, 3, 0, 0, 7, 0),
    ('규칙만', 'G4-ground'): (14, 12, 12, 2, 0.9167, 1, 0, 0, 2, 0),
    ('규칙만', 'G4-sweep'): (13, 13, 12, 3, 0.6667, 2, 0, 1, 0, 0),
    ('규칙만', 'S5'): (6, 0, 0, 5, 0.0, 0, 0, 0, 6, 0),
    ('규칙만', '전체'): (52, 36, 34, 18, 0.3796, 6, 0, 2, 16, 0),
    ('규칙만', '첫 범위'): (36, 23, 22, 14, 0.3571, 5, 0, 1, 13, 0),
    ('다수결 (같은 세트)', 'G2r'): (2, 1, 0, 2, 0.0, 0, 0, 1, 1, 0),
    ('다수결 (같은 세트)', 'G4-edges'): (17, 12, 7, 6, 0.1667, 1, 0, 0, 0, 0),
    ('다수결 (같은 세트)', 'G4-ground'): (14, 14, 14, 2, 1.0, 2, 0, 0, 0, 0),
    ('다수결 (같은 세트)', 'G4-sweep'): (13, 12, 12, 3, 0.6667, 2, 0, 0, 0, 1),
    ('다수결 (같은 세트)', 'S5'): (6, 0, 0, 5, 0.0, 0, 0, 0, 6, 0),
    ('다수결 (같은 세트)', '전체'): (52, 39, 33, 18, 0.2778, 5, 0, 1, 7, 1),
    ('다수결 (같은 세트)', '첫 범위'): (36, 24, 19, 14, 0.2143, 3, 0, 0, 6, 1),
    ('다수결 (한 묶음 빼기)', 'G2r'): (2, 0, 0, 2, 0.0, 0, 1, 0, 1, 1),
    ('다수결 (한 묶음 빼기)', 'G4-edges'): (17, 5, 0, 6, 0.0, 0, 0, 0, 0, 0),
    ('다수결 (한 묶음 빼기)', 'G4-ground'): (14, 14, 14, 2, 1.0, 2, 0, 0, 0, 0),
    ('다수결 (한 묶음 빼기)', 'G4-sweep'): (13, 1, 1, 3, 0.3333, 1, 0, 0, 11, 1),
    ('다수결 (한 묶음 빼기)', 'S5'): (6, 0, 0, 5, 0.0, 0, 0, 0, 6, 0),
    ('다수결 (한 묶음 빼기)', '전체'): (52, 20, 15, 18, 0.1667, 3, 1, 0, 18, 2),
    ('다수결 (한 묶음 빼기)', '첫 범위'): (36, 6, 1, 14, 0.0714, 1, 0, 0, 17, 1),
    ('만든 사례 · 규칙만', 'G4-edges'): (6, 6, 6, 6, 1.0, 6, 0, 2, 0, 0),
    ('만든 사례 · 규칙만', 'G4-sweep'): (2, 0, 0, 2, 0.0, 0, 0, 0, 2, 0),
    ('만든 사례 · 규칙만', '전체'): (8, 6, 6, 8, 0.75, 6, 0, 2, 2, 0),
    ('만든 사례 · 규칙만', '첫 범위'): (8, 6, 6, 8, 0.75, 6, 0, 2, 2, 0),
    ('만든 사례 · 다수결 (회귀 세트로 정함)', 'G4-edges'): (6, 4, 0, 6, 0.0, 0, 0, 0, 0, 2),
    ('만든 사례 · 다수결 (회귀 세트로 정함)', 'G4-sweep'): (2, 0, 0, 2, 0.0, 0, 0, 0, 0, 0),
    ('만든 사례 · 다수결 (회귀 세트로 정함)', '전체'): (8, 4, 0, 8, 0.0, 0, 0, 0, 0, 2),
    ('만든 사례 · 다수결 (회귀 세트로 정함)', '첫 범위'): (8, 4, 0, 8, 0.0, 0, 0, 0, 0, 2),
    ('만든 사례 · 지름길 (회귀 세트로 정한 칸)', 'G4-edges'): (6, 4, 0, 6, 0.0, 0, 0, 0, 0, 2),
    ('만든 사례 · 지름길 (회귀 세트로 정한 칸)', 'G4-sweep'): (2, 0, 0, 2, 0.0, 0, 0, 0, 2, 0),
    ('만든 사례 · 지름길 (회귀 세트로 정한 칸)', '전체'): (8, 4, 0, 8, 0.0, 0, 0, 0, 2, 2),
    ('만든 사례 · 지름길 (회귀 세트로 정한 칸)', '첫 범위'): (8, 4, 0, 8, 0.0, 0, 0, 0, 2, 2),
    ('지름길 (같은 세트)', 'G2r'): (2, 1, 0, 2, 0.0, 0, 0, 1, 1, 0),
    ('지름길 (같은 세트)', 'G4-edges'): (17, 15, 12, 6, 0.5833, 3, 0, 0, 0, 0),
    ('지름길 (같은 세트)', 'G4-ground'): (14, 14, 14, 2, 1.0, 2, 0, 0, 0, 0),
    ('지름길 (같은 세트)', 'G4-sweep'): (13, 13, 13, 3, 1.0, 3, 0, 1, 0, 0),
    ('지름길 (같은 세트)', 'S5'): (6, 1, 1, 5, 0.2, 1, 0, 0, 5, 0),
    ('지름길 (같은 세트)', '전체'): (52, 44, 40, 18, 0.5278, 9, 0, 2, 6, 0),
    ('지름길 (같은 세트)', '첫 범위'): (36, 29, 26, 14, 0.5357, 7, 0, 1, 5, 0),
    ('지름길 (한 묶음 빼기)', 'G2r'): (2, 1, 0, 2, 0.0, 0, 0, 1, 1, 0),
    ('지름길 (한 묶음 빼기)', 'G4-edges'): (17, 6, 3, 6, 0.25, 1, 0, 0, 9, 0),
    ('지름길 (한 묶음 빼기)', 'G4-ground'): (14, 12, 12, 2, 0.9167, 1, 0, 0, 2, 0),
    ('지름길 (한 묶음 빼기)', 'G4-sweep'): (13, 2, 1, 3, 0.3333, 1, 0, 1, 0, 0),
    ('지름길 (한 묶음 빼기)', 'S5'): (6, 0, 0, 5, 0.0, 0, 0, 0, 6, 0),
    ('지름길 (한 묶음 빼기)', '전체'): (52, 21, 16, 18, 0.2407, 3, 0, 2, 18, 0),
    ('지름길 (한 묶음 빼기)', '첫 범위'): (36, 8, 4, 14, 0.1786, 2, 0, 1, 15, 0),
}


def key(t):
    return (t["n"], t["type_ok"], t["full_ok"], t["groups"], round(t["group_mean"], 4), t["group_all"], t["risk"],
            t["handover_ok"], t["handover_needless"], t["handover_missed"])


def table():
    cases = REPO / "eval" / "handoff" / "cases"
    res = S.run_baselines(cases)
    made = S.run_constructed(cases, REPO / "eval" / "handoff" / "constructed")
    got = {}
    for prefix, rr in (("", res), ("만든 사례 · ", made)):
        for b, r in rr.items():
            for row, t in [("전체", r["summary"]["전체"]), ("첫 범위", r["summary"]["첫 범위"])] + list(r["summary"]["by_handoff"].items()):
                got[(prefix + b, row)] = key(t)
    return got


def rule_list_matches():
    """규칙 층의 답 = 사례 파일의 rule_solvable · rule_id (생성 스크립트의 EDGES_RULE 등), 틀린 답 0."""
    import json
    from handoff import rules, baselines as B
    bad = []
    for d in ("cases", "constructed"):
        for p in sorted((REPO / "eval" / "handoff" / d).glob("*.json")):
            c = json.loads(p.read_text())
            out = rules.apply(c["given"])
            lab = c["label"]
            rid = out and next((b[5:] for b in out["basis"] if b.startswith("rule:")), None)
            if out is None and lab["rule_solvable"]:
                # 바닥 2건 — ground_align 이 null 이라 규칙이 답하지 않는다(설계안 3절, 알려진 것)
                if c["given"]["id"] not in KNOWN_UNANSWERED:
                    bad.append((c["given"]["id"], "rule_solvable 인데 해당 없음"))
            elif out is not None:
                main_ok = B.matches(out["action"], lab["action"])
                alt_ok = any(B.matches(out["action"], a) for a in (lab.get("acceptable") or []))
                if not (lab["rule_solvable"] and lab["rule_id"] == rid and (main_ok or alt_ok)):
                    bad.append((c["given"]["id"], "규칙의 답이 정답 · rule_id 와 다르다", out["action"], lab["action"]))
                elif not main_ok and c["given"]["id"] not in KNOWN_ACCEPTABLE:
                    bad.append((c["given"]["id"], "acceptable 로만 맞는다 — 알려진 목록에 없다", out["action"], lab["action"]))
    return bad


# 규칙의 답이 본 정답이 아니라 acceptable 로 맞는 사례 — stalker run_01_1102 (본 정답 재생성 · 원판 수용도 기록, PS 963)
KNOWN_ACCEPTABLE = {"g4sweep-stalker_run_01_1102-20261102"}


KNOWN_UNANSWERED = {"g4ground-listener_roar-20261026", "g4ground-listener_x_stalker_run_fwd-20261026"}


def main():
    bad = rule_list_matches()
    for b in bad:
        print("   ❌ 규칙", b)
    got = table()
    ok = bool(EXPECTED) and not bad
    for k in sorted(set(got) | set(EXPECTED)):
        same = got.get(k) == EXPECTED.get(k)
        ok &= same
        if not same:
            print(f"   ❌ {k}: 고정값 {EXPECTED.get(k)} ≠ 지금 {got.get(k)}")
    if not EXPECTED:
        print("   ❌ 고정값이 비어 있다")
    print(f"\n{'✅ 전체 통과' if ok else '❌ 실패 있음 — 세트가 바뀌었으면 결과 표 · 문서 수치와 함께 고친다'} ({len(got)}행)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
