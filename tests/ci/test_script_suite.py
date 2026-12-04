"""기존 스크립트형 시험(tests/test_*.py)을 pytest 로 한 번에 돌리는 러너 — CI 용.

  pytest tests/ci -v -rs

시험 파일은 각자 `python3 tests/test_X.py` 로 돌고 종료 코드로 합격을 알린다. 이 러너는 그 파일을
하나씩 subprocess 로 실행하고(같은 인터프리터 = sys.executable) 종료 코드 0 을 확인할 뿐, 시험 내용은 건드리지 않는다.
tests/ 전체를 pytest 가 수집하게 두지 않는다 — test_s2_prompt · test_track_stitch 에 def test_ 함수가 있어 이중 실행된다.

목록은 2026-11-18 조사(미러를 가린 상태, Python 3.9)에서 정했다:
  RUN  — 끝까지 실행 9 + 부분 실행 4 (미러 없는 절은 시험이 스스로 건너뛰고 0 으로 끝난다)
         + 2026-11-21 test_orch_boundary (끝까지 실행, 가짜 Blender — 미러 · Blender 불필요)
         + 2026-11-23 test_gen_veo_batch (끝까지 실행 — API 를 부르지 않는 요청 조립 · 판정 시험)
  SKIP — 미러 없이는 아무것도 돌지 않거나(종료 0 이지만 검사 0건), 실물 절 0건을 실패로 세는 시험
tests/test_*.py 가 늘거나 줄면 목록과 어긋나 수집 단계에서 멈춘다 — 새 시험을 조용히 빠뜨리지 않는다.
"""
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
REPO = TESTS.parent

RUN = [
    # 끝까지 실행
    "test_blend_track_seam.py",
    "test_g3.py",
    "test_g4_rules.py",
    "test_gate_g2r.py",
    "test_ground_align.py",
    "test_orch_character.py",
    "test_orch_boundary.py",
    "test_orch_motion51.py",
    "test_orch_reentry.py",       # 2026-11-26 — --from · 재진입 (끝까지 실행, 가짜 run · 가짜 Blender)
    "test_part_islands.py",
    "test_restore_probe.py",
    "test_s2_prompt.py",
    "test_seam_smooth.py",
    # 부분 실행 (미러 절은 시험이 건너뜀)
    "test_track_stitch.py",
    "test_g1a_terms.py",
    "test_keyframe_gap.py",
    "test_review_tools.py",
    # 2026-11-23 — feature/veo-batch 머지와 함께 (끝까지 실행, google-genai 불필요 · API 호출 없음)
    "test_gen_veo_batch.py",
    # 2026-11-29 — 인계 결정 기록 형식 검사 (끝까지 실행, 표준 라이브러리만 — eval/handoff)
    "test_handoff_cases.py",
    # 2026-11-29 — 인계 처리 에이전트 0단계 (끝까지 실행, 표준 라이브러리만 · LLM 호출 없음)
    "test_handoff_score.py",        # 채점기 · 예측 형식 · 규칙 층 (가짜 사례 손계산)
    "test_handoff_situation.py",    # live 상황 묶음 (가짜 run)
    "test_handoff_baselines.py",    # 비교 기준 점수 고정값 — 세트가 바뀌면 먼저 실패
    "test_set_clip_option.py",      # 역할표 옵션 도구 — 허용 키 2개 · 백업 · dry-run · 거부
    "test_handoff_agent.py",        # 인계 에이전트 루프 — 가짜 모델 대본(승인 · 상한 · 규칙 · 인자 · 키 누출)
    "test_handoff_agent_eval.py",   # 에이전트 CLI · 오프라인 평가 실행기 · 재현 사례 사본 준비 (가짜 모델)
    # 2026-12-01 — HTTP 승인 창구 1단계: 승인된 대기 계획 실행 (끝까지 실행, 가짜 모델 · 가짜 실행기)
    "test_handoff_resume.py",
    # 2026-12-02 — HTTP 승인 창구 2단계: HTTP 층 (TestClient · 가짜 모델 · 가짜 실행기, requirements-ci 의 fastapi)
    "test_handoff_http.py",
    # 2026-12-04 — 보는 판단 자리: 사람에게 붙이는 볼 프레임 · 사람의 보는 판단 기록 (끝까지 실행, 가짜 run · 가짜 모델)
    "test_handoff_view_check.py",
]

MIRROR = "미러 필요"
BLENDER = "Blender 필요"
BLENDER_MIRROR = "Blender · 미러 필요"
NO_REAL = "실물 절 0건이라 실패 집계"
SKIP = {
    "test_g1a_reselect.py": MIRROR,
    "test_keyframe_leg.py": MIRROR,
    "test_orchestrate_dryrun.py": MIRROR,
    "test_orchestrate_g1a.py": MIRROR,
    "test_motion_bake.py": BLENDER_MIRROR,
    "test_gate_s2.py": NO_REAL,
    "test_gate_g2.py": NO_REAL,
    "test_handoff_live.py": MIRROR,     # 2026-11-29 — 맥 미러 run 6건으로 live 대 평가 세트 S5 비교
}

# 의존성이 없으면 스스로 건너뛰고 0 으로 끝나는 시험 — CI 에서는 그 길을 실패로 본다(맥에서 손으로 돌릴 때의 건너뜀은 그대로)
MUST_RUN = {"test_handoff_http.py": "requirements-ci.txt 의 fastapi · starlette · pydantic · httpx"}

TAIL = 30
TIMEOUT_S = 900

_found = sorted(p.name for p in TESTS.glob("test_*.py"))
_listed = sorted(RUN + list(SKIP))
if _found != _listed:
    raise RuntimeError("tests/ci 목록이 tests/test_*.py 와 다르다 — "
                       f"목록에 없음 {sorted(set(_found) - set(_listed))}, "
                       f"파일 없음 {sorted(set(_listed) - set(_found))}")

CASES = [pytest.param(n, id=n) for n in RUN] + \
        [pytest.param(n, id=n, marks=pytest.mark.skip(reason=r)) for n, r in SKIP.items()]


@pytest.mark.parametrize("name", CASES)
def test_script(name, capsys):
    r = subprocess.run([sys.executable, str(TESTS / name)], cwd=REPO,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=TIMEOUT_S)
    if r.returncode != 0:
        tail = "\n".join(r.stdout.splitlines()[-TAIL:])
        pytest.fail(f"{name} 종료 코드 {r.returncode} — 출력 마지막 {TAIL}줄:\n{tail}", pytrace=False)
    lines = r.stdout.splitlines()
    n_ok = sum("✅" in l for l in lines)
    with capsys.disabled():                  # 통과한 시험도 검사 수 · 마지막 줄을 CI 로그에 남긴다(건너뜀으로 끝난 0 과 구별)
        print(f"\n    [{name}] ✅ {n_ok}개 · 마지막 줄: {(lines or [''])[-1][:160]}")
    if name in MUST_RUN and (n_ok == 0 or any(l.startswith("건너뜀") for l in lines)):
        pytest.fail(f"{name} 는 CI 에서 실제로 돌아야 한다 — 건너뜀으로 끝났거나 검사 0개 "
                    f"(의존성 누락? {MUST_RUN[name]}):\n" + "\n".join(lines[-TAIL:]), pytrace=False)
