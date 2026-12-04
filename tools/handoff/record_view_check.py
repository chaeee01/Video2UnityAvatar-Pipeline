#!/usr/bin/env python3
"""사람의 보는 판단 기록 — 멈춘 run 하나에 "보임 / 안 보임 · 본 화면" 을 사람 결정 기록(handoff_decision/2)으로 남긴다.

  python3 tools/handoff/record_view_check.py --run <데이터 뿌리>/runs/<run> --data-root <데이터 뿌리> \\
      --action accept|seam_smooth|escalate|… --visible yes|no --screen unity_game_camera|blender_playback|playback_frames|video \\
      [--motion playback|still] [--frames 71,77,83] [--by user|game_team] [--date 2026-12-04] \\
      [--distance "<본 거리 — 자유 글 200자>"] [--note "<메모 — 자유 글 500자>"] [--handoff G4-edges] [--character <캐릭터>] [--dry-run]

결과: <run>/handoff/decision_human_<일시>.json — decided_by.kind = human, label.evidence 에 {"view_check": {...}}
(+ 같은 run 에 에이전트 결정 기록이 있으면 가장 최근 것을 {"agent_record": "handoff/<파일>"} 로 잇는다. 없어도 쓴다).
덮어쓰지 않는다(새 파일만 — 이미 있으면 멈춘다). --dry-run 은 쓸 내용만 보여 준다.
순서: 화면을 본다 → 이 명령으로 남긴다 → 조치한다. G4 를 다시 판정(--resume)하거나 --from BAKE 를 시작한 뒤에는 그 인계가
시도 이력의 마지막이 아니어서 "멈추지 않았다" 로 멈춘다(docs/HANDOFF_AGENT.md 6절).

실제 데이터의 run 에도 쓸 수 있다 — 사람이 결정을 남기는 도구라 tools/review/accept_clip.py 와 같은 관례(대상 경로를 사람이 준다)다.
run 의 다른 파일(attempts · 판정 · 역할표)은 읽기만 한다.

이 기록은 에이전트 입력으로 흘러가지 않는다: 에이전트의 조회 도구와 build_given 은 run 의 handoff/ 폴더를 읽지 않는다.
G4 수용(accept_clip.py) 의 --reason 글에는 "보임 / 안 보임" 을 쓰지 않는다 — 그 글은 G4 판정 reasons 를 거쳐 모델에게 갈 수 있다.
"""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from handoff import rules                                      # noqa: E402
from handoff.agent.redact import Redactor                       # noqa: E402
from handoff.predict import ACTIONS                             # noqa: E402
from handoff.situation import build_given                       # noqa: E402

REPO = TOOLS.parent
SCREENS = ("unity_game_camera", "blender_playback", "playback_frames", "video")
MOTIONS = ("playback", "still")
BY = ("user", "game_team")
DISTANCE_MAX, NOTE_MAX = 200, 500


def _text(limit):
    def f(s):
        if len(s) > limit:
            raise argparse.ArgumentTypeError(f"{limit}자 이하")
        return s
    return f


def _frames(s):
    try:
        out = [int(x) for x in s.split(",") if x.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError("쉼표로 나눈 정수 — 예: 71,77,83")
    if any(x < 0 for x in out):
        raise argparse.ArgumentTypeError("0 이상")
    return out


def _date(s):
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError("YYYY-MM-DD")
    return s


def parser():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--data-root", required=True, help="데이터 뿌리(…/data)")
    ap.add_argument("--character")
    ap.add_argument("--handoff", help="run 에 인계가 여럿이면 하나 (예: G4-edges)")
    ap.add_argument("--action", required=True, choices=sorted(ACTIONS), help="사람이 정한 조치")
    ap.add_argument("--visible", required=True, choices=["yes", "no"], help="티가 났는가")
    ap.add_argument("--screen", required=True, choices=SCREENS, help="본 화면")
    ap.add_argument("--motion", choices=MOTIONS, help="재생으로 봤는가 · 정지 화면으로 봤는가")
    ap.add_argument("--frames", type=_frames, default=None, help="본 프레임 번호(쉼표)")
    ap.add_argument("--by", choices=BY, default="user")
    ap.add_argument("--date", type=_date, default=str(date.today()))
    ap.add_argument("--distance", type=_text(DISTANCE_MAX), default=None, help=f"본 거리 · 각도(자유 글 {DISTANCE_MAX}자)")
    ap.add_argument("--note", type=_text(NOTE_MAX), default=None, help=f"메모(자유 글 {NOTE_MAX}자)")
    ap.add_argument("--dry-run", action="store_true", help="쓸 내용만 보여 주고 쓰지 않는다")
    return ap


def _args_for(action, handoff):
    if action == "accept" and handoff.startswith("G4-"):
        return {"gate": handoff[3:]}
    if action == "escalate":
        return {"kind": "other"}
    return {}


def build(a):
    """인자 → (run 폴더, 기록 dict). 멈출 일은 SystemExit(메시지)."""
    data, run = Path(a.data_root).resolve(), Path(a.run).resolve()
    if data.name != "data":
        raise SystemExit(f"[오류] 데이터 뿌리는 …/data 여야 한다: {data}")
    if run.parent != data / "runs":
        raise SystemExit(f"[오류] run 폴더가 {data / 'runs'} 아래가 아니다: {run}")
    meta = json.loads((run / "run.json").read_text()) if (run / "run.json").exists() else {}
    givens = build_given(run, data, meta.get("character") or a.character)
    pick = [g for g in givens if a.handoff in (None, g["handoff"])]
    if not pick:
        raise SystemExit(f"[오류] 이 run 은 그 인계 자리에서 멈추지 않았다 (인계: {[g['handoff'] for g in givens]})")
    if len(pick) > 1:
        raise SystemExit(f"[오류] 인계가 여럿이다 — --handoff 로 하나를 고른다: {[g['handoff'] for g in pick]}")
    given = pick[0]
    n = (given.get("situation") or {}).get("frames")
    if a.frames and isinstance(n, int) and any(x >= n for x in a.frames):
        raise SystemExit(f"[오류] 프레임 번호가 클립 프레임 수({n})를 넘는다: {a.frames}")
    if not given.get("date"):
        given["date"] = given["inputs_checked"] = a.date
        given["id"] = given["id"].rstrip("-") + "-" + a.date.replace("-", "")
        given["situation_note"] = "시도 이력에 멈춘 시각(at)이 없어 date 는 기록한 날"
    vc = {"visible": a.visible == "yes", "screen": a.screen, "motion": a.motion, "frames": a.frames,
          "by": a.by, "date": a.date, "distance": a.distance, "note": a.note}
    action = {"type": a.action, "args": _args_for(a.action, given["handoff"])}
    rule = rules.apply(given)
    rid = next((b[5:] for b in rule["basis"] if b.startswith("rule:")), None) if rule else None
    ev = [{"view_check": vc}]
    agent = sorted(p.name for p in (run / "handoff").glob("decision_*.json")
                   if not p.name.startswith("decision_human_") and not p.name.endswith("_trace.json")) \
        if (run / "handoff").is_dir() else []
    if agent:
        ev.append({"agent_record": f"handoff/{agent[-1]}"})
    rec = {
        "schema": "handoff_decision/2",
        "set": "live",
        "given": given,
        "label": {
            "delivered_as": None,
            "action": action,
            "acceptable": None,
            "reason": f"사람의 보는 판단 — {'보임' if vc['visible'] else '안 보임'}({a.screen})",
            "reason_missing": None,
            "decided_by": {"kind": "human"},
            "approval": None,
            "outcome": None,
            "rule_solvable": rule is not None,
            "rule_id": rid,
            "evidence": ev,
            "redactions": [],
            "decision_group": {"id": f"human-{given['id']}", "size": 1, "evidence": [], "note": "사람의 보는 판단 — 단독"},
            "context_after": None,
        },
    }
    red = Redactor(roots={"data": [data, Path(a.data_root)], "repo": [REPO]})
    rec, notes = red.obj(rec)
    if notes:
        rec["label"]["redactions"] = [{"field": "기록 전체(자유 글 · 경로)", "what": n} for n in notes]
    return run, rec


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        run, rec = build(a)
    except (OSError, ValueError) as e:
        print(f"[오류] {e}")
        return 1
    text = json.dumps(rec, ensure_ascii=False, indent=1) + "\n"
    if a.dry_run:
        print(text, end="")
        print("(dry-run — 쓰지 않았다)")
        return 0
    out = run / "handoff"
    out.mkdir(exist_ok=True)
    f = out / f"decision_human_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
    try:
        with open(f, "x") as fh:                    # 덮어쓰지 않는다
            fh.write(text)
    except FileExistsError:
        print(f"[오류] 이미 있다 — 덮어쓰지 않는다: handoff/{f.name}")
        return 1
    print(f"기록함: handoff/{f.name}  ({rec['label']['reason']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
