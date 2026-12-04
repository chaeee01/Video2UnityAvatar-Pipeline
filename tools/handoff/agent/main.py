#!/usr/bin/env python3
"""인계 처리 에이전트 1단계 — 멈춘 run 하나를 맡는다(조회 → 판단 → 계획 → 사람 승인 → 실행 → 결정 기록).

  python3 tools/handoff/agent/main.py --run <볼륨>/data/runs/<run> --data-root <볼륨>/data \\
      [--character <캐릭터>] [--handoff G4-ground] --model gemini-3.8-flash [--non-interactive]

사람 승인은 이 터미널에서만 받는다(정확히 yes). --non-interactive 면 승인 대기 파일(run/handoff/pending_*.json)을 남기고 끝낸다.
1단계는 실제 데이터(기본 ~/data — --real-data 로 바꿀 수 있다) 안의 run 은 실행하지 않는다 — 시험 볼륨 사본에서만.
키는 환경 변수 GEMINI_API_KEY 만(docs/HANDOFF_AGENT.md 사용법). 결과: run/handoff/decision_*.json(+ _trace.json).
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from handoff.agent import approval as AP, loop as L, record as RC      # noqa: E402
from handoff.agent.view_frames import summary, view_frames      # noqa: E402
from handoff.agent.prompt import REPO, system_prompt                    # noqa: E402
from handoff.agent.world import LiveWorld, WorldError                   # noqa: E402


def make_model(name, **kw):
    from handoff.agent import model_fake as F
    if name == "fake-rule-policy":
        return F.RulePolicyModel()
    if name == "fake-scripted-normal":
        return F.ScriptedModel(F.DEMO_NORMAL, name=name)
    from handoff.agent.model_gemini import GeminiModel
    return GeminiModel(name, **kw)


def add_limit_args(ap):
    for k, v in L.LIMITS.items():
        ap.add_argument(f"--max-{k.replace('_', '-')}", type=type(v), default=None, help=f"인계당 상한 (기본 {v})")


def limits_from(a):
    return {k: getattr(a, f"max_{k}") for k in L.LIMITS if getattr(a, f"max_{k}", None) is not None}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--data-root", required=True, help="<볼륨>/data (시험 볼륨 사본)")
    ap.add_argument("--character")
    ap.add_argument("--handoff", help="run 에 인계가 여럿이면 하나 (예: G4-ground)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt-version", default="agent_v1")
    ap.add_argument("--non-interactive", action="store_true")
    ap.add_argument("--real-data", help="실제 데이터 뿌리(실행 금지) — 기본 ~/data")
    ap.add_argument("--exec-python", help="실행 단계(역할표 도구 · orchestrate.py)의 인터프리터 — 절대 경로. 기본은 이 인터프리터. "
                                          "Blender 구간 모듈(numpy · joblib)이 있어야 한다 — 계획 단계에서 점검")
    add_limit_args(ap)
    a = ap.parse_args()
    try:
        world = LiveWorld(a.run, a.data_root, REPO, character=a.character, handoff=a.handoff, real_data=a.real_data,
                          exec_python=a.exec_python)
    except (WorldError, OSError, ValueError) as e:
        print(f"[오류] {e}")
        return 1
    if world.given is None:
        print(f"[오류] 이 run 은 인계 자리에서 멈추지 않았다 (인계: {world.handoffs})")
        return 1
    try:
        model = make_model(a.model)
    except Exception as e:                                    # 키 · 단가 · SDK — 키 값은 메시지에 없다
        print(f"[오류] 모델을 준비하지 못했다: {e}")
        return 1
    sysp, ver = system_prompt(a.prompt_version)
    pend = Path(a.run) / "handoff" / f"pending_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
    approver = AP.PendingApprover(pend) if a.non_interactive else AP.TerminalApprover()
    agent = L.Agent(model, world, approver, sysp, limits=limits_from(a))
    g = world.given
    agent.run(f"인계: run {world.run_dir.name}, 클립 {world.name}, 캐릭터 {world.character}, 인계 종류 {g['handoff']}. "
              f"도구로 조회하고 기준 문서대로 결정하라.")
    dec, tr = RC.write(agent, world.run_dir, g, getattr(model, "name", a.model), ver, RC.repo_commit(REPO), roots=world.roots)
    d = agent.decision
    print(f"결정: {d['action']['type']} {d['action']['args'] or ''}  unsure={d['unsure']}")
    print(f"  사유: {d['reason']}")
    print(f"  결정 기록: {dec}\n  도구 기록: {tr}")
    if agent.pending:
        print(f"  승인 대기 파일: {agent.pending.path}")
    vf = summary(view_frames(g, world.data))
    if vf:
        print(f"  {vf}")
    u = agent.usage
    print(f"  모델 호출 {u['model_calls']} · 도구 호출 {u['tool_calls']} · 토큰 {u['input_tokens']}/{u['output_tokens']} · ${u['cost_usd']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
