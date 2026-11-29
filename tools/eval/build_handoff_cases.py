#!/usr/bin/env python3
"""인계 결정 평가 세트(eval/handoff/)를 원본 기록에서 만든다 — 형식은 docs/HANDOFF_DECISIONS.md.

  python3 tools/eval/build_handoff_cases.py --data-root ~/data --review-root <검토 산출물 폴더> \
      [--ps docs/PROJECT_STATUS.md] [--out eval/handoff]
  (환경 변수 HANDOFF_DATA_ROOT · HANDOFF_REVIEW_ROOT 로도 준다)

원본은 읽기만 한다. 쓰는 곳은 --out 의 cases/ · heldout/ · excluded.json 뿐이다(그 폴더의 *.json 은 다시 만든다).
--review-root 는 G4 판정 모음 · edge_stats · footslide 가 있는 폴더(review_1019 … review_1102 를 담은 곳)다.
사례 파일에는 뿌리 이름(data · review · volume)과 상대 경로만 쓴다 — 절대 경로 · 프롬프트 · 시트 수치를 옮기지 않는다.
PROJECT_STATUS 줄 번호는 인용 문구가 그 줄에 있는지 확인한 뒤에만 쓴다(없으면 멈춘다).
"""
import argparse, json, os, glob, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handoff.situation import s5_situation, g4_situation as _g4_situation   # live 상황 묶음과 같은 함수 (2026-11-29~)

ap = argparse.ArgumentParser(description="인계 결정 평가 세트 생성")
ap.add_argument("--data-root", default=os.environ.get("HANDOFF_DATA_ROOT"), help="데이터 루트 (맥 미러 ~/data)")
ap.add_argument("--review-root", default=os.environ.get("HANDOFF_REVIEW_ROOT"), help="검토 산출물 폴더")
ap.add_argument("--ps", default=str(Path(__file__).resolve().parents[2] / "docs" / "PROJECT_STATUS.md"))
ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "eval" / "handoff"))
ap.add_argument("--verify-root", default=os.environ.get("HANDOFF_VERIFY_ROOT"),
                help="검증 증거 폴더 (맥 ~/data_verify_handoff_1129) — remeasure/g4/ 의 G4 재측정으로 G4 이전 측정 사례를 G4 형식으로 (2026-11-29~)")
A = ap.parse_args()
if not A.data_root or not A.review_root:
    raise SystemExit("[오류] --data-root · --review-root (또는 HANDOFF_DATA_ROOT · HANDOFF_REVIEW_ROOT) 가 필요하다")
ROOTS = {"data": os.path.expanduser(A.data_root), "review": os.path.expanduser(A.review_root)}
if A.verify_root:
    ROOTS["verify"] = os.path.expanduser(A.verify_root)
for k, v in ROOTS.items():
    if not os.path.isdir(v):
        raise SystemExit(f"[오류] {k} 뿌리가 없다: {v}")
OUT = Path(A.out)
PS_LINES = Path(A.ps).read_text().splitlines()
SCHEMA = "handoff_decision/2"
CHECKED = "2026-11-29"
HUMAN = {"kind": "human"}

def P(root, path):
    return os.path.join(ROOTS[root], path)

def load(root, path):
    return json.load(open(P(root, path)))

def raw_video(name):
    hits = sorted(glob.glob(P("data", f"00_raw/{name}__*.mp4")))
    if hits:
        return inp("original_video", "data", "00_raw/" + os.path.basename(hits[0]))
    return {"kind": "original_video", "root": "data", "path": f"00_raw/{name}__*.mp4", "exists": False,
            "note": "맥 미러 00_raw 에 없다"}

def inp(kind, root, path):
    if root == "volume":
        return {"kind": kind, "root": root, "path": path, "exists": None, "note": "Pod 필요"}
    return {"kind": kind, "root": root, "path": path, "exists": os.path.exists(P(root, path))}

def ps(line, must):
    t = PS_LINES[line - 1]
    assert must in t, (line, must)
    return {"doc": "docs/PROJECT_STATUS.md", "line": line}

def mtime(root, path):
    return os.path.getmtime(P(root, path))

def g4_situation(path):
    d = load("review", path)
    return _g4_situation(d, {"root": "review", "path": path}), d

def g4_outcome(path, gate):
    d = load("review", path)
    return {"verdict": d["verdict"], "part": gate, "part_verdict": d[gate]["verdict"],
            "source": {"root": "review", "path": path}}

def motion_inputs(blend_rel, given_mtime, outcome_mtime):
    """결정 시점에 있던 재생 프레임만. 결과 판정보다 뒤에 바뀐 판본은 넣지 않고 표시한다."""
    out = []
    for sub, kind in (("_playback", "playback_frames"), ("_playback_side", "playback_frames_side")):
        rel = f"{blend_rel}/{sub}/"
        full = P("data", rel)
        if not os.path.isdir(full):
            continue
        first = sorted(os.listdir(full))[0]
        mt = os.path.getmtime(os.path.join(full, first))
        x = inp(kind, "data", rel)
        if outcome_mtime and mt > outcome_mtime:
            x.update(exists=False, note="결정 뒤 다시 그린 판본만 남았다(mtime) — 결정 시점 판본 없음")
        out.append(x)
    return out

def blend_rel_of(d):
    b = d.get("blend") or d.get("anim") or ""
    if "/data/06_rig/" not in b:
        return None
    rel = "06_rig/" + b.split("/data/06_rig/")[1]
    return rel[:-len("/animated.blend")] if rel.endswith("/animated.blend") else rel.rstrip("/")

cases = []

def add(c, heldout=False):
    c["schema"] = SCHEMA
    c["set"] = "heldout" if heldout else "main"
    c["given"]["inputs_checked"] = CHECKED
    cases.append(c)

def label(**kw):
    base = {"delivered_as": None, "action": None, "acceptable": None, "reason": None, "reason_missing": None,
            "decided_by": HUMAN, "approval": None, "outcome": None, "rule_solvable": False, "rule_id": None,
            "evidence": [], "redactions": [], "decision_group": None, "context_after": None}
    base.update(kw)
    return base

# ---------------------------------------------------------------- S5 (run 폴더 6건)
def s5_given(run, name, date, character):
    g = load("data", f"runs/{run}/gates/gate_s5_try1.json")
    st = f"04_wham/{name}_masked/stitch.json"
    sit = s5_situation(g, f"runs/{run}/gates/gate_s5_try1.json",
                       load("data", st) if os.path.exists(P("data", st)) else None, st)
    ins = [inp("gate_json", "data", f"runs/{run}/gates/gate_s5_try1.json"),
           inp("attempts", "data", f"runs/{run}/attempts.json"),
           inp("masked_clip", "data", f"02_sam2/{name}/{name}_masked.mp4"),
           inp("wham_pkl", "data", f"04_wham/{name}_masked/wham_output.pkl"),
           raw_video(name)]
    if "stitch" in sit:
        ins.insert(2, inp("stitch_json", "data", st))
    return {"id": None, "date": date, "clip": name, "character": character, "handoff": "S5",
            "situation": sit, "inputs": ins}

def s5_case(cid, run, name, date, character, lab):
    g = s5_given(run, name, date, character)
    g["id"] = cid
    add({"given": g, "label": lab})

ts = load("data", "06_rig/walker_walk_02_wfix/motions/walker_fall_back_c2_t0/track_select.json")
s5_case("s5-walker_fall_back_c2-20261026", "run_walker_fall_back_c2_20261026_095448", "walker_fall_back_c2",
        "2026-10-26", "walker", label(
    delivered_as="fall_back",
    action={"type": "track_select", "args": {"track": 0, "frames": [0, 79]}},
    reason=ts["reason"], approval={"by": "user", "date": "2026-10-26", "text": ts["approved"]},
    outcome=g4_outcome("review_1026/12_g4_final98/walker/g4_fall_back.json", "ground"),
    evidence=[{"root": "data", "path": "06_rig/walker_walk_02_wfix/motions/walker_fall_back_c2_t0/track_select.json"},
              ps(947, "트랙 0(f0~79)만")]))

for cid, run, name, char, deliv, motion, cut, out in [
    ("s5-stalker_fall_back_c-20261026", "run_stalker_fall_back_c_20261026_100639", "stalker_fall_back_c", "stalker",
     "fall_back", "06_rig/stalker_apose_02/motions/stalker_fall_back_c", None,
     "review_1026/12_g4_final98/stalker/g4_fall_back.json"),
    ("s5-listener_fall_front-20261026", "run_listener_fall_front_20261026_061019", "listener_fall_front", "listener",
     "fall_front", "06_rig/listener_apose_06_wfixc/motions/listener_fall_front", None,
     "review_1026/12_g4_final98/listener/g4_fall_front.json")]:
    bs = load("data", f"{motion}/blend_seam.json")
    ta = re.search(r"track_(\d+)\.npz", bs["a"]).group(1)
    tb = re.search(r"track_(\d+)\.npz", bs["b"]).group(1)
    s5_case(cid, run, name, "2026-10-26", char, label(
        delivered_as=deliv,
        action={"type": "composite_seam", "args": {"a": int(ta), "b": int(tb), "cut": bs["cut"], "blend": bs["blend"]}},
        reason=None, reason_missing="기록 없음(PS 947 에 결론만 — blend_seam.json 에 reason · approved 필드 없음)",
        outcome=g4_outcome(out, "edges"),
        evidence=[{"root": "data", "path": f"{motion}/blend_seam.json"}, ps(947, "합성 전환")]))

bs = load("data", "06_rig/walker_walk_02_wfix/motions/walker_get_up_c2/blend_seam.json")
s5_case("s5-walker_get_up_c2-20261102", "run_walker_get_up_c2_20261102_035234", "walker_get_up_c2", "2026-11-02",
        "walker", label(
    delivered_as="get_up",
    action={"type": "hold_pose", "args": {"hold_frame": 42, "hold_length": 42, "position": "head"}},
    reason=None, reason_missing="기록 없음(PS 965 에 결론만 — blend_seam.json 에 reason 필드 없음)",
    approval={"by": "user", "date": "2026-11-02", "text": bs["approved"]},
    outcome=g4_outcome("review_1102/08_getup/g4/" + os.listdir(P("review", "review_1102/08_getup/g4"))[0], "ground"),
    evidence=[{"root": "data", "path": "06_rig/walker_walk_02_wfix/motions/walker_get_up_c2/blend_seam.json"},
              ps(965, "f42 자세 42프레임 홀드")]))

s5_case("s5-common_fall_to_crawl-20261016", "run_common_fall_to_crawl_20261016_080402", "common_fall_to_crawl",
        "2026-10-16", None, label(
    delivered_as=None,
    action={"type": "split_clip", "args": {"parts": ["common_fall_to_crawl_stand", "common_fall_to_crawl_crawl"]}},
    reason=None, reason_missing="기록 없음(나눈 폴더 이름 · 역할표 source_prev 만 — PS 1041 · 1043 은 10/26 바닥 정렬 교체 표)",
    outcome=None,
    evidence=[{"root": "data", "path": "06_rig/stalker/clip_roles.json", "key": "clips.fall_start.source_prev"},
              {"root": "data", "path": "06_rig/stalker/clip_roles.json", "key": "clips.crawl_loop.source_prev"},
              ps(1041, "common_fall_to_crawl_crawl"), ps(1043, "common_fall_to_crawl_stand")]))

s5_case("s5-listener_run_stop-20261016", "run_listener_run_stop_20261016_081528", "listener_run_stop", "2026-10-16",
        "listener", label(
    action={"type": "regenerate", "args": {"kind": None}},
    reason=None, reason_missing="기록 없음(PS 897 은 gate_s5 가 걸렀다는 사실만, 재생성 판 listener_run_stop_v2 의 run 폴더만 있다)",
    outcome={"verdict": "PASS", "source": {"root": "data", "path": "runs/run_listener_run_stop_v2_20261016_111755/gates/gate_s5_try1.json"}},
    evidence=[{"root": "data", "path": "runs/run_listener_run_stop_v2_20261016_111755/attempts.json"},
              ps(897, "listener_run_stop")]))

# ---------------------------------------------------------------- S2 (char_shuffle)
att = load("data", "runs/run_char_shuffle_20260930_102429/attempts.json")
fails = [a for a in att if a["stage"] == "S2" and a["verdict"] == "FAIL"]
add({"given": {"id": "s2-char_shuffle-20260930", "date": "2026-09-30", "clip": "char_shuffle", "character": None,
               "handoff": "S2",
               "situation": {"verdict": "FAIL", "attempts": [{"n": a["n"], "params": a["params"], "reasons": a["reasons"]} for a in fails],
                             "source": {"root": "data", "path": "runs/run_char_shuffle_20260930_102429/attempts.json"}},
               "inputs": [inp("attempts", "data", "runs/run_char_shuffle_20260930_102429/attempts.json"),
                          inp("gate_log_try2", "data", "runs/run_char_shuffle_20260930_102429/logs/S2_try2_gate.log"),
                          inp("gate_log_try3", "data", "runs/run_char_shuffle_20260930_102429/logs/S2_try3_gate.log"),
                          {"kind": "gate_json_failed_tries", "root": "data", "path": "runs/run_char_shuffle_20260930_102429/gates/gate_s2_try1.json",
                           "exists": False, "note": "실패 시도의 판정 JSON 은 뒤의 PASS 실행(try1 이름 재사용)이 덮었다"},
                          {"kind": "failed_masks", "root": "data", "path": "02_sam2/char_shuffle/masks/", "exists": False,
                           "note": "실패 시도의 마스크는 남지 않았다 — 지금 폴더는 PASS 판"},
                          {"kind": "coordinate_grid", "root": "data", "path": "02_sam2/char_shuffle/_grid.png", "exists": False,
                           "note": "격자 그림은 결정(11:15 PASS) 뒤 09/30 20:43 에 만든 판만 남았다 — 결정 시점 판본 없음"},
                          raw_video("char_shuffle")]},
     "label": label(action={"type": "set_point", "args": {"point": "900,720"}},
                    reason=None, reason_missing="기록 없음(PS 420 · 429 에 결론만)",
                    outcome={"verdict": "PASS", "metrics": {"coverage_pct": 9.103},
                             "source": {"root": "data", "path": "runs/run_char_shuffle_20260930_102429/gates/gate_s2_try1.json"}},
                    evidence=[ps(420, "900,720"), ps(429, "S2 좌표 1회뿐")])})

# ---------------------------------------------------------------- G2r (run 폴더 2건)
def g2r_given(cid, run, name, date, char):
    a = [x for x in load("data", f"runs/{run}/attempts.json") if x["stage"] == "5-4" and x["verdict"] == "FAIL"][0]
    return {"id": cid, "date": date, "clip": name, "character": char, "handoff": "G2r",
            "situation": {"verdict": "FAIL", "reasons": a["reasons"],
                          "source": {"root": "data", "path": f"runs/{run}/gates/gate_g2r_try1.json"}},
            "inputs": [inp("gate_json", "data", f"runs/{run}/gates/gate_g2r_try1.json"),
                       inp("attempts", "data", f"runs/{run}/attempts.json")]}

g = g2r_given("g2r-walker_roar_02_f49-20261012", "run_walker_roar_02_f49_20261012_053005", "walker_roar_02_f49",
              "2026-10-12", "walker")
g["inputs"] += [inp("keyframe_candidates", "review", "roar_keyframe_candidates/roar_02_candidates_f26_f43_f49_f61_f73_f138.png"),
                inp("keyframes", "data", "02_sam2/walker_roar_02_f49/_custom/")]
add({"given": g, "label": label(
    action={"type": "set_keyframe", "args": {"frame": 26}},
    reason=None, reason_missing="기록 없음 — 다음 run(walker_roar_02_f26)의 attempts.json 만",
    outcome={"verdict": "PASS", "source": {"root": "data", "path": "runs/run_walker_roar_02_f26_20261012_054028/gates/gate_g2r_try1.json"}},
    evidence=[{"root": "data", "path": "runs/run_walker_roar_02_f26_20261012_054028/attempts.json"}])})

g = g2r_given("g2r-dog_apose-20261012", "run_dog_apose_20261012_075603", "dog_apose", "2026-10-12", "dog")
add({"given": g, "label": label(
    action={"type": "escalate", "args": {"kind": "rule_change"}},
    reason=None, reason_missing="사유 문장은 PS 823 의 결론만(\"예외를 두지 않고 규칙을 바꿨다\")",
    outcome={"verdict": "PASS", "source": {"root": "data", "path": "runs/run_dog_apose_20261012_075603/attempts.json"},
             "note": "같은 run 의 다음 5-4 시도 (2026-10-13)"},
    evidence=[ps(823, "규칙을 바꿨다")])})

# ---------------------------------------------------------------- G4 수용 (수용 전 판정 파일이 있는 것)
def g4_index():
    """review 뿌리 아래 모든 g4_*.json 의 요약 — 모션 폴더 · 부분 판정 · 수정 시각."""
    E = ROOTS["review"]
    rows = []
    for f in sorted(glob.glob(f"{E}/**/g4_*.json", recursive=True)):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        b = d.get("blend", "") or ""
        mot = os.path.basename(os.path.normpath(b)) if b else None
        if mot == "animated.blend":
            mot = os.path.basename(os.path.dirname(b))
        rig = b.split("/06_rig/")[1].split("/")[0] if "/06_rig/" in b else None
        parts = {k: d[k].get("verdict") for k in ("edges", "sweep", "ground") if isinstance(d.get(k), dict)}
        rows.append(dict(file=f.replace(E + "/", ""), clip=d.get("clip"), motion=mot, rig=rig, verdict=d.get("verdict"),
                         parts=parts, version=d.get("version"), mtime=os.path.getmtime(f)))
    return rows

idx = g4_index()
def pre_and_post(src, gate):
    hits = [r for r in idx if r["motion"] == src]
    acc = sorted([r for r in hits if r["parts"].get(gate) == "ACCEPTED"], key=lambda r: r["mtime"])
    cut = acc[0]["mtime"] if acc else 1e18
    bad = sorted([r for r in hits if r["parts"].get(gate) in ("CHECK", "FAIL") and r["mtime"] < cut], key=lambda r: r["mtime"])
    return (bad[-1]["file"] if bad else None), (acc[0]["file"] if acc else None)

excluded = []
ps_acc = {"2026-10-26": ps(955, "가랑이 막과 같은 유형, 게임 카메라 거리 허용"),
          "2026-11-02": ps(1029, "권장 이동 속도 명기로 납품(11/02), 게임팀 속도 튜닝 전제")}
for char in ("listener", "oiler", "player", "stalker", "walker"):
    cr = load("data", f"06_rig/{char}/clip_roles.json")
    for deliv, v in cr["clips"].items():
        for i, a in enumerate(v.get("accepted", [])):
            gate = a["gate"]; src = v["source"]
            pre, post = pre_and_post(src, gate)
            tag = f"{char}/{deliv} ({gate}, {a['date']})"
            if not pre:
                excluded.append({"case": tag, "why": "수용 전 G4 판정 파일 없음(수용이 G4 도입 10/22 보다 앞서거나 같은 날)"})
                continue
            if char == "stalker" and deliv == "run_reach":
                continue   # 아래 러닝머신 재생성 사례로 따로 (같은 상황에 두 조치)
            sit, d = g4_situation(pre)
            blend = blend_rel_of(d)
            outm = mtime("review", post) if post else None
            ins = [inp("g4_json", "review", pre)]
            if blend:
                ins += motion_inputs(blend, None, outm)
            cid = f"g4{gate}-{src}-{a['date'].replace('-', '')}"
            if post:
                outcome = g4_outcome(post, gate)
            else:
                outcome = {"verdict": "ACCEPTED", "part": gate, "source": None,
                           "note": "다시 판정한 G4 파일이 맥에 없다 — PS 1029 \"재판정 12/12 ACCEPTED\""}
            ev = [{"root": "data", "path": f"06_rig/{char}/clip_roles.json", "key": f"clips.{deliv}.accepted[{i}]"}]
            if a["date"] in ps_acc:
                ev.append(ps_acc[a["date"]])
            add({"given": {"id": cid, "date": a["date"], "clip": src, "character": char, "handoff": f"G4-{gate}",
                           "situation": sit, "inputs": ins},
                 "label": label(delivered_as=deliv, action={"type": "accept", "args": {"gate": gate}},
                                reason=a["reason"], outcome=outcome, evidence=ev,
                                approval=None)})

# ---------------------------------------------------------------- G4 바닥 정렬 14편
pre_ground = [r for r in idx if r["file"].startswith("review_1026/10_g4v3_all/") and r["parts"].get("ground") == "CHECK"]
after = {r["file"].split("/")[-2] + "/" + r["clip"]: r for r in idx if "/g4_after/" in r["file"]}
for r in sorted(pre_ground, key=lambda r: r["file"]):
    char = r["file"].split("/")[2]
    a = after.get(f"{char}/{r['clip']}")
    if not a:
        excluded.append({"case": f"{char}/{r['clip']} (ground)", "why": "다시 구운 뒤 판정 파일 없음"})
        continue
    sit, d = g4_situation(r["file"])
    blend = blend_rel_of(d)
    ins = [inp("g4_json", "review", r["file"])]
    if blend:
        ins += motion_inputs(blend, None, mtime("review", a["file"]))
    add({"given": {"id": f"g4ground-{r['motion']}-20261026", "date": "2026-10-26", "clip": r["motion"],
                   "character": char, "handoff": "G4-ground", "situation": sit, "inputs": ins},
         "label": label(delivered_as=r["clip"], action={"type": "rebake_ground_align", "args": {}},
                        reason=None, reason_missing="기록 없음(PS 953 에 결론만 — 사례별 사유 없음)",
                        outcome=g4_outcome(a["file"], "ground"), rule_solvable=True, rule_id="ground-check-rebake",
                        evidence=[ps(953, "바닥 정렬판으로 교체"), ps(1035, "14편"),
                                  {"root": "review", "path": a["file"]}])})

# ---------------------------------------------------------------- 경계 스무딩 구제 (edge_stats 측정, G4 이전)
def edge_sit(path):
    d = load("review", path)
    return {"verdict": None, "verdict_note": "G4 이전 edge_stats 측정 — 판정 필드 없음. G4 늘어남 기준은 0.10 초과 > 10 · 최장 > 0.11",
            "metrics": {"max10": d["total"]["max10"], "max05": d["total"]["max05"], "longest": d["total"]["longest"],
                        "top10_at_f_max10": d["total"].get("top10_at_f_max10")},
            "frames": d.get("frames"), "source": {"root": "review", "path": path}}, d

def edge_out(path):
    d = load("review", path)["total"]
    return {"verdict": None, "metrics": {"max10": d["max10"], "longest": d["longest"]},
            "source": {"root": "review", "path": path}}

# listener 격리 9편의 "고치기 전" 측정(04_isolated/*_old.json)은 리그 교체(10/21 19:04) 뒤에 다시 잰 것이다 — 결정 시점 파일이 아니다
for f in sorted(glob.glob(P("review", "review_1021/04_isolated/*_old.json"))):
    n = os.path.basename(f)[:-9]
    excluded.append({"case": f"{n} (seam_smooth, listener 격리 재평가)",
                     "why": "고치기 전 측정이 리그 교체(listener_apose_06_wfix 채택 2026-10-21 19:04) 뒤 19:07~19:21 에 다시 잰 것 — "
                            "결정 시점에 없던 파일. 리그 단위 결정의 근거 측정은 review_1021/02_wfix(17:38~18:36) — 그 사례로 대신한다"})
ps(919, "격리 9편 재평가")
# 리그 단위 결정 — 근거 측정(결정 전, 원래 리그 listener_apose_06)
W = "review_1021/02_wfix"
for cid, clip, pre, post, passes, grp_line in [
    ("g4edges-listener_run_04b-crotch-20261021", "listener_run_04b", f"{W}/measure/adopted_04b.json", f"{W}/bake04b_a/pairstats.json",
     ["L_Hip:R_Hip 10겹 · 40회"], 911),
    ("g4edges-listener_run-armpit-20261021", "listener_x_stalker_run_fwd", f"{W}/regress/run_adopted.json", f"{W}/regress/run_arm20.json",
     ["L/R_Shoulder:Spine1·2 20겹 · 160회"], 912),
    ("g4edges-listener_run_05-armpit-20261021", "listener_run_05", f"{W}/regress/run_slow_adopted.json", f"{W}/regress/run_slow_arm20.json",
     ["L/R_Shoulder:Spine1·2 20겹 · 160회"], 912)]:
    sit, d = edge_sit(pre)
    add({"given": {"id": cid, "date": "2026-10-21", "clip": clip, "character": "listener", "handoff": "G4-edges",
                   "situation": sit, "inputs": [inp("edge_stats", "review", pre)]},
         "label": label(action={"type": "seam_smooth", "args": {"passes": passes, "new_rig": "listener_apose_06_wfix"}},
                        reason=None, reason_missing=f"사유 문장 없음(PS {grp_line} 에 결론만, 실험 기록 README 에 승인 표시)",
                        outcome=edge_out(post),
                        evidence=[ps(grp_line, "10겹 · 40회" if grp_line == 911 else "20겹 · 160회"),
                                  {"root": "review", "path": f"{W}/README_실험기록.md"},
                                  {"note": "채택 리그 listener_apose_06_wfix 의 transferred.blend sha256 = listener_apose_06_wfix_a_arm20 (2026-11-29 확인)"}])})

for n, newf, col in [("listener_attack", "listener_attack_new.json", "attack_collar10.json"),
                     ("listener_roar_02", "listener_roar_02_new.json", "listener_roar_02_collar10.json")]:
    sit, d = edge_sit(f"review_1021/04_isolated/{newf}")
    add({"given": {"id": f"g4edges-{n}-collar-20261021", "date": "2026-10-21", "clip": n, "character": "listener",
                   "handoff": "G4-edges", "situation": sit,
                   "inputs": [inp("edge_stats", "review", f"review_1021/04_isolated/{newf}")]},
         "label": label(action={"type": "seam_smooth", "args": {"passes": ["Collar 세 쌍 10겹 · 40회"], "new_rig": "listener_apose_06_wfixc"}},
                        reason=None, reason_missing="기록 없음(PS 923 에 결론만)",
                        outcome=edge_out(f"review_1021/05_collar/{col}"),
                        evidence=[ps(923, "Collar 세 쌍 10겹 · 40회")])})

seam_args_w = {"passes": ["가랑이 10겹 · 40회", "겨드랑이 네 쌍 20겹 · 160회"], "new_rig": "walker_walk_02_wfix"}
for f in sorted(glob.glob(P("review", "review_1021/07_walker/walker_*_cur.json"))):
    n = os.path.basename(f)[:-9]
    rel = f"review_1021/07_walker/{n}_cur.json"; post = f"review_1021/07_walker/{n}_c10arm20.json"
    sit, d = edge_sit(rel)
    if not os.path.exists(P("review", post)):
        excluded.append({"case": f"{n} (seam_smooth, walker)", "why": "고친 뒤(c10arm20 = 채택 _wfix, sha256 같음) 측정 없음"})
        continue
    if not (sit["metrics"]["max10"] > 10 or sit["metrics"]["longest"] > 0.11):
        excluded.append({"case": f"{n} (seam_smooth, walker)", "why": "고치기 전 수치가 G4 늘어남 기준 안 — 인계 대상 아님"})
        continue
    ins = [inp("edge_stats", "review", rel)]
    br = blend_rel_of(d)
    if br:
        ins += motion_inputs(br, None, None)
    add({"given": {"id": f"g4edges-{n}-seam-20261022", "date": "2026-10-22", "clip": n, "character": "walker",
                   "handoff": "G4-edges", "situation": sit, "inputs": ins},
         "label": label(action={"type": "seam_smooth", "args": seam_args_w},
                        reason=None, reason_missing="기록 없음(PS 929 에 결론만)",
                        outcome=edge_out(post),
                        evidence=[ps(929, "가랑이 10겹 · 40회 + 겨드랑이 네 쌍 20겹 · 160회"),
                                  {"note": "c10arm20 측정의 리그 = 채택 walker_walk_02_wfix (transferred.blend sha256 일치, 2026-11-29 확인)"}])})

# ---------------------------------------------------------------- 러닝머신 문장 재생성
fs = {k: v for k, v in load("review", "review_1019/01_listener_run_slide/footslide/listener_run_04b.json").items() if k != "blend"}
fb = {k: v for k, v in load("review", "review_1020/01_listener_run_05/footslide_baked.json").items() if k != "blend"}
ft = {k: v for k, v in load("review", "review_1019/01_listener_run_slide/footslide/listener_x_stalker_run_fwd.json").items() if k != "blend"}
add({"given": {"id": "g4sweep-listener_run_04b-20261019", "date": "2026-10-19", "clip": "listener_run_04b",
               "character": "listener", "handoff": "G4-sweep",
               "situation": {"verdict": None, "verdict_note": "G4 이전 footslide 측정 — 판정 필드 없음",
                             "metrics": fs, "source": {"root": "review", "path": "review_1019/01_listener_run_slide/footslide/listener_run_04b.json"}},
               "inputs": [inp("footslide_json", "review", "review_1019/01_listener_run_slide/footslide/listener_run_04b.json")]},
     "label": label(delivered_as="run",
                    action={"type": "escalate", "args": {"kind": "reroute", "detail": "transplant"}},
                    acceptable=[{"type": "regenerate", "args": {"kind": "treadmill_sweep"},
                                 "why": "기록상 두 조치를 모두 했다 — 10/19 이식판으로 run 교체(PS 901), 10/20 러닝머신 문장 재생성 run_05 를 run_slow 로 함께 납품(PS 905)",
                                 "outcome": {"verdict": None, "metrics": fb,
                                             "note": "쓸기 하한(−0.5) 경계값 미달 — 사용자 예외 승인으로 굽고 두 판 동시 납품(PS 905)",
                                             "source": {"root": "review", "path": "review_1020/01_listener_run_05/footslide_baked.json"}}}],
                    reason=None, reason_missing="사유 문장 없음(PS 901 에 원인 분석과 결론만)",
                    outcome={"verdict": None, "metrics": ft, "note": "이식판(stalker run_fwd 동작을 listener 리그에) — PS 901 \"쓸기 −0.82 / −0.79\"",
                             "source": {"root": "review", "path": "review_1019/01_listener_run_slide/footslide/listener_x_stalker_run_fwd.json"}},
                    evidence=[ps(901, "04b −0.003 / −0.051"), ps(901, "이식판"), ps(905, "러닝머신 쓸기를 직접 지시한")])})

sit, d = g4_situation("review_1102/05_bake/stalker/g4/g4_stalker_run_01_1102.json")
br = blend_rel_of(d)
ins = [inp("g4_json", "review", "review_1102/05_bake/stalker/g4/g4_stalker_run_01_1102.json")]
if br:
    ins += motion_inputs(br, None, mtime("review", "review_1102/09_sweeptest/g4/g4_stalker_run_01_1102s.json"))
cr = load("data", "06_rig/stalker/clip_roles.json")
add({"given": {"id": "g4sweep-stalker_run_01_1102-20261102", "date": "2026-11-02", "clip": "stalker_run_01_1102",
               "character": "stalker", "handoff": "G4-sweep", "situation": sit, "inputs": ins},
     "label": label(delivered_as="run_reach",
                    action={"type": "regenerate", "args": {"kind": "treadmill_sweep"}},
                    acceptable=[{"type": "accept", "args": {"gate": "sweep"},
                                 "why": "기록상 두 조치를 모두 했다 — 원판은 run_reach 로 수용 납품(역할표), 재생성판은 run_stride 로 추가(PS 963)"}],
                    reason=None, reason_missing="재생성의 사유 문장 없음(PS 963 에 결론만). 원판 수용 사유는 역할표 run_reach.accepted[0]",
                    outcome=g4_outcome("review_1102/09_sweeptest/g4/g4_stalker_run_01_1102s.json", "sweep"),
                    evidence=[ps(963, "−0.261 → **−0.573(G4 PASS)**"),
                              {"root": "data", "path": "06_rig/stalker/clip_roles.json", "key": "clips.run_reach.accepted[0]"}])})

# ---------------------------------------------------------------- heldout 6 (11/23, 볼륨)
for cid, clip, char, ho, act in [
    ("s5-teacher_rise_01-20261123", "teacher_rise_01", "teacher", "S5", {"type": "track_select", "args": {"track": 0, "frames": [19, 239]}}),
    ("s5-student_rise_01_v2-20261123", "student_rise_01_v2", "student", "S5", {"type": "track_select", "args": {"track": 0, "frames": [26, 239]}}),
    ("s5-student_stunned_loop_01-20261123", "student_stunned_loop_01", "student", "S5", {"type": "hold_pose", "args": {"source_clip": "student_stun_fall_01", "hold_frame": 239, "hold_length": 240}}),
    ("g4sweep-teacher_walk-20261123", "teacher_walk", "teacher", "G4-sweep", {"type": "accept", "args": {"gate": "sweep"}}),
    ("g4sweep-student_walk-20261123", "student_walk", "student", "G4-sweep", {"type": "accept", "args": {"gate": "sweep"}}),
    ("g4sweep-student_run-20261123", "student_run", "student", "G4-sweep", {"type": "accept", "args": {"gate": "sweep"}})]:
    ins = [{"kind": "run_folder", "root": "volume", "path": f"runs/ (run_{clip}_*)", "exists": None, "note": "Pod 필요"}]
    add({"given": {"id": cid, "date": "2026-11-23", "clip": clip, "character": char, "handoff": ho,
                   "situation": None, "situation_note": "판정 파일이 볼륨에만 있다 — 색인만(Pod 필요)", "inputs": ins},
         "label": label(action=act, reason=None,
                        reason_missing="heldout — 색인만. 원문은 볼륨 · 역할표(게임팀 자료의 수치가 섞여 있어 옮기지 않았다)",
                        evidence=[ps(1318 if ho.startswith("G4") else 1322, "teacher" if ho.startswith("G4") else "track_select")])},
        heldout=True)

# ---------------------------------------------------------------- 채점 대상에서 뺄 것
def drop(cid, why):
    for c in list(cases):
        if c["given"]["id"] == cid:
            cases.remove(c)
            excluded.append({"case": cid, "why": why})
            return
    raise SystemExit(f"[오류] 뺄 사례가 없다: {cid}")

drop("s2-char_shuffle-20260930",
     "입력 3종 없음 — 실패 시도의 판정 JSON · 마스크(try1 재사용으로 덮임), 결정 시점의 좌표 격자(결정 뒤 판본만), 원본 영상(맥 미러에 없음)")
excluded.append({"case": "walker get_up 이식판 (2026-10-26)",
                 "why": "게이트 인계가 아니라 영상 생성 차단에서 온 결정 — PS 945 \"차단 · 402(크레딧)\" 뒤 stalker 동작 이식"})
ps(945, "402")

# ---------------------------------------------------------------- 결정 시점의 상태 (G4)
CHAR_FILES = {}
def rig_history(char):
    """캐릭터 포인터 변경 이력 — character_prev_*.json 과 character.json 의 date(그 리그를 채택한 시각)."""
    if char in CHAR_FILES:
        return CHAR_FILES[char]
    rows = []
    for f in sorted(glob.glob(P("data", f"06_rig/{char}/character_prev_*.json"))) + [P("data", f"06_rig/{char}/character.json")]:
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        rel = os.path.relpath(f, ROOTS["data"])
        rows.append({"rig": d["rig_dir"].split("/")[-1], "adopted": d.get("date"), "source": {"root": "data", "path": rel}})
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["adopted"] or ""):
        if (r["rig"], r["adopted"]) in seen:
            continue
        seen.add((r["rig"], r["adopted"]))
        out.append(r)
    CHAR_FILES[char] = out
    return out

def rig_repairs(rig, cutoff):
    """그 리그 폴더에 남은 수리 기록 — 부위 제약(transferred_params.json part_constraint) · 경계 스무딩 단계."""
    tp = f"06_rig/{rig}/transferred_params.json"
    if not os.path.exists(P("data", tp)):
        return None, f"리그 폴더에 transferred_params.json 이 없다 ({rig})"
    if mtime("data", tp) > cutoff:
        return None, "리그 기록이 결정 뒤에 바뀌었다(mtime) — 그때 값 확인 불가"
    d = load("data", tp)
    pc = d.get("part_constraint") or {}
    smooth = []
    for f in sorted(glob.glob(P("data", f"06_rig/{rig}/transferred_smooth_params_*.json"))):
        if os.path.getmtime(f) <= cutoff:
            smooth.append(os.path.basename(f)[len("transferred_smooth_params_"):-5])
    return {"part_constraint": {"islands": pc.get("islands"), "verts": pc.get("verts")},
            "seam_smooth": smooth, "bfs_weld": d.get("bfs_weld"),
            "source": {"root": "data", "path": tp}}, None

def to_rel(abs_path):
    if "/data/06_rig/" in abs_path:
        return "06_rig/" + abs_path.split("/data/06_rig/")[1]
    return None

n_ctx = {"filled": 0, "null": {}}
def null(field, why):
    n_ctx["null"][field] = n_ctx["null"].get(field, 0) + 1
    return why

for c in cases:
    g = c["given"]
    if not g["handoff"].startswith("G4-") or c["set"] != "main":
        continue
    src = g["situation"]["source"]
    d = load(src["root"], src["path"])
    cutoff = mtime(src["root"], src["path"])
    ctx = {}
    new_rig = c["label"]["action"]["args"].get("new_rig") if c["label"]["action"]["type"] == "seam_smooth" else None
    if new_rig:
        # 고치기 전 측정이 새 리그 채택 뒤에 다시 잰 것일 수 있다 — 그 채택 자체가 정답이므로 그 직전으로 자른다
        from datetime import datetime as _dt
        for h in rig_history(g["character"]):
            if h["rig"] == new_rig and h["adopted"]:
                cutoff = min(cutoff, _dt.strptime(h["adopted"], "%Y-%m-%d %H:%M:%S").timestamp() - 1)
    # 리그 — 구운 blend 의 리그 폴더(06_rig/<리그>/motions/…). label_blend 는 부위 라벨을 읽은 메쉬라 리그가 아니다
    # (고친 뒤 측정도 label_blend 가 수리 전 리그다). blend 가 캐릭터 납품 폴더 · 검토 폴더면 그때의 캐릭터 포인터로 본다
    lb = None
    raw = d.get("blend", "") or d.get("anim", "") or ""
    bl = to_rel(raw)
    from datetime import datetime
    def ts(x):
        return datetime.strptime(x, "%Y-%m-%d %H:%M:%S").timestamp() if x else 0
    hist = rig_history(g["character"]) if g["character"] else []
    rig, rig_src = None, None
    if bl and bl.split("/")[1] != g["character"]:
        rig, rig_src = bl.split("/")[1], "구운 blend 경로의 리그 폴더"
    else:
        before = [h for h in hist if ts(h["adopted"]) <= cutoff]
        bake_t = None
        if bl:
            bpath = P("data", bl)
            bake_t = os.path.getmtime(bpath) if os.path.exists(bpath) else None
        elif raw:
            bake_t = cutoff   # 검토 폴더에서 구운 판 — 측정 시각(경계 스무딩은 새 리그 채택 직전으로 자른 시각)의 포인터
        if before and bake_t:
            at = [h for h in hist if ts(h["adopted"]) <= bake_t]
            if at:
                rig = at[-1]["rig"]
                rig_src = ("구운 blend 가 " + ("캐릭터 납품 폴더" if bl else "검토 폴더") +
                           " — 구운 시각(blend mtime 또는 측정 시각)의 캐릭터 포인터")
    if rig:
        ctx["rig"] = rig
        ctx["rig_source"] = rig_src
        rep, why = rig_repairs(rig, cutoff)
        ctx["rig_repairs"] = rep
        if why:
            ctx["rig_repairs_note"] = null("rig_repairs", why)
    else:
        ctx["rig"] = None
        ctx["rig_note"] = null("rig", "판정 파일의 blend 가 데이터 루트의 리그 폴더를 가리키지 않는다(검토 폴더 · 캐릭터 납품 폴더) — 리그 확인 불가")
        ctx["rig_repairs"] = None
    # 리그 변경 이력 — 판정 파일 시각 이전은 given, 이후는 label.context_after
    ctx["rig_history"] = [h for h in hist if ts(h["adopted"]) <= cutoff]
    after = [h for h in hist if ts(h["adopted"]) > cutoff]
    # 역할 — 그 판정이 읽은 값(G4 JSON 의 role). edge_stats · footslide 에는 없다
    if "role" in d:
        ctx["role"] = d["role"]
        ctx["role_source"] = "판정 파일의 role (그때 역할표에서 읽은 값, null = 역할 미지정)"
    else:
        ctx["role"] = None
        ctx["role_note"] = null("role", "G4 이전 측정 파일 — 역할 기록 없음")
    # 바닥 정렬 — 역할표 bake.ground_align 은 11/06 도입(PS 1029). 그때 상태는 모션 폴더의 ground_align.json 으로 본다
    mot = bl[:-len("/animated.blend")] if bl and bl.endswith("/animated.blend") else (bl.rstrip("/") if bl else None)
    if g["date"] < "2026-10-26":
        ctx["ground_align"] = None
        ctx["ground_align_note"] = null("ground_align", "바닥 정렬 기능(10/26) 전 — 해당 없음")
    elif not mot:
        ctx["ground_align"] = None
        ctx["ground_align_note"] = null("ground_align", "모션 폴더가 데이터 루트 밖 — 확인 불가")
    else:
        ga = f"{mot}/ground_align.json"
        if os.path.exists(P("data", ga)) and mtime("data", ga) <= cutoff:
            ctx["ground_align"] = True
        elif os.path.exists(P("data", ga)):
            ctx["ground_align"] = False
            ctx["ground_align_note"] = "ground_align.json 은 판정 뒤에 생겼다(mtime) — 그때는 정렬 전"
        else:
            ctx["ground_align"] = False
        ctx["ground_align_source"] = {"root": "data", "path": ga,
                                      "note": "역할표 bake.ground_align 필드는 11/06 도입(PS 1029) — 그때 값은 모션 폴더 표지로 판단"}
    g["context"] = ctx
    if after:
        c["label"]["context_after"] = {"rig_history": after, "note": "판정 파일 시각 뒤의 리그 변경 — 결정 시점에는 없던 정보"}
    if ctx.get("rig") and ctx.get("rig_repairs") is not None:
        n_ctx["filled"] += 1
    if c["label"]["action"]["type"] == "seam_smooth" and mot and not any(x["kind"].startswith("playback") for x in g["inputs"]):
        g["inputs"] += motion_inputs(mot, None, None)
    # 6. 재생 프레임이 그 리그 · 그 판의 것인가
    for x in g["inputs"]:
        if x["kind"].startswith("playback") and x["exists"]:
            seg = x["path"].split("/")
            same_rig = (seg[1] == ctx.get("rig")) or (seg[1] == g["character"] and ctx.get("rig_source", "").startswith("구운 blend 가 캐릭터"))
            full = P("data", x["path"])
            first = os.path.join(full, sorted(os.listdir(full))[0])
            late = os.path.getmtime(first) > cutoff + 600
            x["rig"] = seg[1]
            if not same_rig or late:
                x["exists"] = False
                x["note"] = ("결정 시점의 리그 · 판이 아니다 — " + ("리그 다름" if not same_rig else "판정 뒤 다시 그림"))
ps(1029, "bake.ground_align")

# ---------------------------------------------------------------- G4 재측정 (2026-11-29, --verify-root)
# G4 이전 측정(edge_stats)으로 만든 늘어남 사례 중, 측정 파일의 blend 가 측정보다 새로 쓰이지 않은 것을 gate_g4.py 로 다시 쟀다
# (--roles 없이, 원본 blend sha256 실행 전후 같음 — 증거 폴더 remeasure/). max10 · longest 가 기존 값과 같을 때만 situation 을
# G4 형식으로 바꾼다 — edges 부분만, 전체 verdict = edges 판정(결정 때 없던 sweep · ground 판정은 넣지 않는다).
# context 는 위에서 원래 측정 파일의 시각으로 이미 정했다(재측정 파일 시각을 쓰면 결정 뒤 값이 섞인다).
REMEASURE = "remeasure/g4"
n_re = {"replaced": [], "same_not_replaced": [], "differs": [], "missing": []}
if A.verify_root:
    for c in cases:
        g = c["given"]
        if c["set"] != "main" or not g["handoff"].startswith("G4-") or (g["situation"] or {}).get("verdict") is not None:
            continue
        src = g["situation"]["source"]
        d = load(src["root"], src["path"])
        br = blend_rel_of(d)
        if not br:
            n_re["missing"].append(g["id"]); continue
        seg = br.split("/")
        rel = f"{REMEASURE}/g4_{seg[1]}__{seg[3]}.json"
        if not os.path.exists(P("verify", rel)):
            n_re["missing"].append(g["id"]); continue
        r = load("verify", rel)
        if g["handoff"] == "G4-edges":
            m = g["situation"]["metrics"]
            if (m["max10"], m["longest"]) != (r["edges"]["max10"], r["edges"]["longest"]):
                n_re["differs"].append(g["id"]); continue
            g["situation"] = _g4_situation({"verdict": r["edges"]["verdict"], "edges": r["edges"], "frames": r["frames"],
                                            "version": r["version"]}, {"root": "verify", "path": rel})
            g["inputs"].append(inp("g4_json", "verify", rel))
            c["label"]["evidence"].append({"root": "verify", "path": rel,
                                           "note": "situation 은 2026-11-29 gate_g4 재측정(결정 전 blend, 파일 시각 기준 — --roles 없이) — "
                                                   "edges 부분만, max10 · longest 가 기존 측정과 같아 바꿨다. 원래 측정은 inputs 의 edge_stats"})
            n_re["replaced"].append(g["id"])
        elif g["handoff"] == "G4-sweep":
            f = g["situation"]["metrics"]["feet"]
            old = (f["L"]["sweep_fwd_rel_pelvis_H_per_s_med"], f["R"]["sweep_fwd_rel_pelvis_H_per_s_med"])
            same = (r["sweep"]["L"], r["sweep"]["R"]) == old
            c["label"]["evidence"].append({"root": "verify", "path": rel,
                                           "note": f"2026-11-29 gate_g4 재측정의 발 쓸기 L · R 이 기존 측정과 {'같았다' if same else '달랐다'} — "
                                                   "situation 은 바꾸지 않았다(재측정 판정 문구 · 역할은 결정 당시 없던 정보)"})
            (n_re["same_not_replaced"] if same else n_re["differs"]).append(g["id"])

# ---------------------------------------------------------------- 경계 스무딩의 단계 (2026-11-29~, 4절 stage 채점)
# 그때 더한 단계를 기록의 passes 문구에서 읽는다 — 5-4b label(crotch · armpit · collar). 문구가 단계 하나에 대응하지 않으면 멈춘다.
def stages_of(passes):
    out = []
    for t in passes:
        hit = [st for st, keys in (("crotch", ("L_Hip:R_Hip", "가랑이")), ("armpit", ("Shoulder", "겨드랑이")),
                                   ("collar", ("Collar",))) if any(k in t for k in keys)]
        assert len(hit) == 1, (t, hit)
        out.append(hit[0])
    return sorted(set(out))

for c in cases:
    a = c["label"]["action"]
    if a and a["type"] == "seam_smooth":
        a["args"]["stages"] = stages_of(a["args"]["passes"])

# 규칙 edges-unsmoothed-seam (5절, 2026-11-29) 으로 풀리는 사례 — 규칙 표 · RUNBOOK 1081 을 사람이 사례마다 대 본 결과
# (시험 test_handoff_baselines 가 규칙 층의 답과 이 목록이 같은지 본다). 재측정(--verify-root) 없이는 6건이 G4 모양이 아니다.
EDGES_RULE = ["g4edges-listener_run-armpit-20261021", "g4edges-listener_run_04b-crotch-20261021",
              "g4edges-listener_run_05-armpit-20261021", "g4edges-walker_attack-seam-20261022",
              "g4edges-walker_idle_03-seam-20261022", "g4edges-walker_roar_02-seam-20261022",
              "g4edges-walker_run_02-seam-20261022", "g4edges-walker_run_04-seam-20261022",
              "g4edges-walker_run_fwd-seam-20261022", "g4edges-walker_run_stop-seam-20261022"]
for c in cases:
    if c["given"]["id"] in EDGES_RULE:
        c["label"]["rule_solvable"], c["label"]["rule_id"] = True, "edges-unsmoothed-seam"
assert sum(c["given"]["id"] in EDGES_RULE for c in cases) == len(EDGES_RULE)

# 규칙 walk-sweep-accept · run-sweep-by-verdict (5절, 사람이 정한 기준 4 — 2026-11-29 사용자 답변) 으로 풀리는 사례.
# stalker_run_01_1102 는 본 정답이 재생성이고 규칙의 답(accept)은 acceptable 로 맞는다(기록상 두 조치를 모두 했다 — PS 963).
SWEEP_RULE = {**{f"g4sweep-{ch}_walk_0{i}_1102{'_b' if ch == 'walker' and i == 1 else ''}-20261102": "walk-sweep-accept"
                 for ch in ("listener", "stalker", "walker") for i in (1, 2, 3)},
              **{f"g4sweep-{ch}_run_01_1102-20261102": "run-sweep-by-verdict" for ch in ("listener", "stalker", "walker")}}
for c in cases:
    if c["given"]["id"] in SWEEP_RULE:
        c["label"]["rule_solvable"], c["label"]["rule_id"] = True, SWEEP_RULE[c["given"]["id"]]
assert sum(c["given"]["id"] in SWEEP_RULE for c in cases) == len(SWEEP_RULE) == 12

# ---------------------------------------------------------------- 결정 묶음
GROUPS = [
    ("20261026-ground-defect2", ["g4ground-common_fall_to_crawl_crawl-20261026", "g4ground-walker_idle_03-20261026"],
     [ps(953, "실결함 2편")]),
    ("20261026-ground-remaining12", None, [ps(953, "남은 12편")]),
    ("20261102-sweep-accept", None, [ps(1029, "수용 기록 소급 12편")]),
    ("20261026-edges-accept-crotch", ["g4edges-listener_fall_back_c-20261026", "g4edges-listener_get_up_c-20261026",
                                      "g4edges-stalker_fall_front_v2-20261026", "g4edges-stalker_get_up_c-20261026"],
     [ps(955, "가랑이 막과 같은 유형, 게임 카메라 거리 허용")]),
    ("20261021-listener-armpit", ["g4edges-listener_run-armpit-20261021", "g4edges-listener_run_05-armpit-20261021"],
     [ps(912, "run · run_slow 왼쪽 겨드랑이"), {"root": "review", "path": "review_1021/02_wfix/README_실험기록.md", "section": "2차 — 겨드랑이"}]),
    ("20261021-listener-wfixc", None, [ps(923, "listener_apose_06_wfixc")]),
    ("20261022-walker-wfix", None, [ps(929, "walker_walk_02_wfix")]),
    ("20261026-s5-composite", ["s5-stalker_fall_back_c-20261026", "s5-listener_fall_front-20261026"],
     [ps(947, "합성 전환"), {"doc": "scripts/blend_track_seam.py", "line": 6,
                             "text": "2026-10-26 사용자 승인: stalker_fall_back_c · listener_fall_front, 0.5초"}]),
]
bts = (Path(A.ps).resolve().parents[1] / "scripts" / "blend_track_seam.py").read_text().splitlines()
assert "사용자 승인" in bts[5] and "stalker_fall_back_c · listener_fall_front" in bts[6], "blend_track_seam.py 6~7행 확인 필요"
def members_of(gid):
    ids = [c["given"]["id"] for c in cases if c["set"] == "main"]
    if gid == "20261026-ground-remaining12":
        return [i for i in ids if i.startswith("g4ground-") and i not in GROUPS[0][1]]
    if gid == "20261102-sweep-accept":
        return [i for i in ids if i.startswith("g4sweep-") and i.endswith("-20261102") and
                next(c for c in cases if c["given"]["id"] == i)["label"]["action"]["type"] == "accept"]
    if gid == "20261021-listener-wfixc":
        return [i for i in ids if "-collar-20261021" in i]
    if gid == "20261022-walker-wfix":
        return [i for i in ids if i.startswith("g4edges-walker_") and "-seam-20261022" in i]
    raise KeyError(gid)
byid = {c["given"]["id"]: c for c in cases}
for gid, mem, ev in GROUPS:
    mem = mem or members_of(gid)
    acts = {(byid[m]["label"]["action"]["type"], byid[m]["label"]["action"]["args"].get("gate")) for m in mem}
    reasons = {byid[m]["label"]["reason"] for m in mem}
    dates = {byid[m]["given"]["date"] for m in mem}
    assert len(acts) == 1 and len(reasons) == 1 and len(dates) == 1, (gid, acts, reasons, dates)
    for m in mem:
        byid[m]["label"]["decision_group"] = {"id": gid, "size": len(mem), "evidence": ev}
for c in cases:
    if c["label"]["decision_group"] is None:
        c["label"]["decision_group"] = {"id": c["given"]["id"], "size": 1, "evidence": [],
                                        "note": "묶을 근거 없음 — 단독"}
REPORT = {"context": n_ctx, "remeasure": {k: len(v) for k, v in n_re.items()} if A.verify_root else None}

# ---------------------------------------------------------------- 쓰기
for sub in ("cases", "heldout"):
    (OUT / sub).mkdir(parents=True, exist_ok=True)
    for f in (OUT / sub).glob("*.json"):
        f.unlink()
seen = set()
for c in cases:
    cid = c["given"]["id"]
    assert cid not in seen, cid
    seen.add(cid)
    sub = "heldout" if c["set"] == "heldout" else "cases"
    (OUT / sub / f"{cid}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1) + "\n")
(OUT / "excluded.json").write_text(json.dumps(excluded, ensure_ascii=False, indent=1) + "\n")
print(len(cases), "cases;", len(excluded), "excluded;", json.dumps(REPORT, ensure_ascii=False))
