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

ap = argparse.ArgumentParser(description="인계 결정 평가 세트 생성")
ap.add_argument("--data-root", default=os.environ.get("HANDOFF_DATA_ROOT"), help="데이터 루트 (맥 미러 ~/data)")
ap.add_argument("--review-root", default=os.environ.get("HANDOFF_REVIEW_ROOT"), help="검토 산출물 폴더")
ap.add_argument("--ps", default=str(Path(__file__).resolve().parents[2] / "docs" / "PROJECT_STATUS.md"))
ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "eval" / "handoff"))
A = ap.parse_args()
if not A.data_root or not A.review_root:
    raise SystemExit("[오류] --data-root · --review-root (또는 HANDOFF_DATA_ROOT · HANDOFF_REVIEW_ROOT) 가 필요하다")
ROOTS = {"data": os.path.expanduser(A.data_root), "review": os.path.expanduser(A.review_root)}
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
    parts = {}
    for k in ("edges", "sweep", "ground"):
        if isinstance(d.get(k), dict):
            parts[k] = {kk: vv for kk, vv in d[k].items()}
    return {"verdict": d["verdict"], "parts": parts, "frames": d.get("frames"), "g4_version": d.get("version"),
            "source": {"root": "review", "path": path}}, d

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
            "evidence": [], "redactions": []}
    base.update(kw)
    return base

# ---------------------------------------------------------------- S5 (run 폴더 6건)
def s5_given(run, name, date, character):
    g = load("data", f"runs/{run}/gates/gate_s5_try1.json")
    m = g["metrics"]
    sit = {"verdict": g["verdict"],
           "metrics": {k: m[k] for k in ("tracks", "chosen", "chosen_frames", "frames_expected", "coverage", "gaps")},
           "reasons": g["reasons"], "warnings": g["warnings"],
           "source": {"root": "data", "path": f"runs/{run}/gates/gate_s5_try1.json"}}
    st = f"04_wham/{name}_masked/stitch.json"
    if os.path.exists(P("data", st)):
        s = load("data", st)
        sit["stitch"] = {"stitched": s.get("stitched"), "reason": s.get("reason"), "seams": s.get("seams"),
                         "source": {"root": "data", "path": st}}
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

seam_args_l = {"passes": ["L_Hip:R_Hip 10겹 · 40회", "L/R_Shoulder:Spine1·2 20겹 · 160회"], "new_rig": "listener_apose_06_wfix"}
for f in sorted(glob.glob(P("review", "review_1021/04_isolated/*_old.json"))):
    n = os.path.basename(f)[:-9]
    rel = f"review_1021/04_isolated/{n}_old.json"
    sit, d = edge_sit(rel)
    if not (sit["metrics"]["max10"] > 10 or sit["metrics"]["longest"] > 0.11):
        excluded.append({"case": f"{n} (seam_smooth, listener)", "why": "고치기 전 수치가 G4 늘어남 기준 안(0.10 초과 ≤ 10 · 최장 ≤ 0.11) — 인계 대상 아님"})
        continue
    ins = [inp("edge_stats", "review", rel),
           inp("compare_video", "review", f"review_1021/04_isolated/{n}_original_vs_newrig.mp4") | {"note": "고친 뒤 판과의 비교 영상 — 채점 전 보여 주지 말 것"}]
    ins = ins[:1]
    add({"given": {"id": f"g4edges-{n}-seam-20261021", "date": "2026-10-21", "clip": n, "character": "listener",
                   "handoff": "G4-edges", "situation": sit, "inputs": ins},
         "label": label(action={"type": "seam_smooth", "args": seam_args_l},
                        reason=None, reason_missing="기록 없음(PS 911 · 919 에 결론만)",
                        outcome=edge_out(f"review_1021/04_isolated/{n}_new.json"),
                        evidence=[ps(911, "L_Hip:R_Hip 10겹 · 40회"), ps(919, "격리 9편 재평가")])})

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
add({"given": {"id": "g4sweep-listener_run_04b-regen-20261020", "date": "2026-10-20", "clip": "listener_run_04b",
               "character": "listener", "handoff": "G4-sweep",
               "situation": {"verdict": None, "verdict_note": "G4 이전 footslide 측정 — 판정 필드 없음",
                             "metrics": fs, "source": {"root": "review", "path": "review_1019/01_listener_run_slide/footslide/listener_run_04b.json"}},
               "inputs": [inp("footslide_json", "review", "review_1019/01_listener_run_slide/footslide/listener_run_04b.json")]},
     "label": label(action={"type": "regenerate", "args": {"kind": "treadmill_sweep"}},
                    reason=None, reason_missing="기록 없음(PS 901 · 905 에 결론만)",
                    outcome={"verdict": None, "metrics": fb, "note": "쓸기 하한(−0.5) 경계값 미달 — 사용자 예외 승인으로 굽고 두 판 동시 납품(PS 905)",
                             "source": {"root": "review", "path": "review_1020/01_listener_run_05/footslide_baked.json"}},
                    evidence=[ps(901, "04b −0.003 / −0.051"), ps(905, "러닝머신 쓸기를 직접 지시한")])})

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
print(len(cases), "cases;", len(excluded), "excluded")
