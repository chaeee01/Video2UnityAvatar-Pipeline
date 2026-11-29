#!/usr/bin/env python3
"""
파이프라인 오케스트레이터 (v1 골격) — 영상 1편 → Unity 반입용 FBX.

설계: docs/ORCHESTRATOR_DESIGN.md (2026-09-29 승인본). 이 파일은 그 설계의 구현이고,
설계는 RUNBOOK 의 코드화다 — 새 절차를 만들지 않는다.

  # Pod 구간
  python orchestrate.py --video /workspace/data/00_raw/zombie_walker.mp4 --name zombie_walker
  # 맥북 구간 (run 폴더·산출물 회수 후)
  python orchestrate.py --name zombie_walker --resume

  --dry-run      실행할 명령과 분기만 출력한다 (아무것도 실행하지 않는다)
  --keyframe     S3 에 넣을 키프레임을 직접 지정 (기본: G1a 재선정 1위). G1a 를 건너뛴다
  --force-keyframe  G1a 가 "다리 벌린 프레임 없음 + 다리 움직임" 으로 인계할 때 강행한다
  --point x,y    S2 시작 좌표 (기본: 프레임 중앙)

  # 동작 트랙 (2026-11-06~) — 클립 영상 → 캐릭터의 채택 리그에 굽기 → G4 → 클립 FBX
  python orchestrate.py --motion --character listener --video <클립>.mp4 --name <클립>    # Pod: G0 → S2 → S5 → 5-1
  python orchestrate.py --motion --character listener --name <클립> --resume             # 맥: BAKE → G4 → CLIPFBX
  G4 가 CHECK/FAIL 이면 클립 FBX 를 내보내지 않고 종료 코드 2 로 멈춘다. 사람이 보고 받아들이면
  tools/review/accept_clip.py 로 수용 기록을 남긴 뒤 --resume (G4 만 다시 판정한다).
  역할표 · 리그를 고친 뒤 다시 굽기: --resume --from BAKE (FBX 만 다시: --from CLIPFBX).

  --from <단계> (2026-11-26~) — 그 단계부터 다시 돈다 (--resume · --run 과 함께). 그 단계와 뒤 단계의 마커는
  done/<단계>.done.superseded_<일시> 로, 다시 돌 단계가 덮을 산출물은 <이름>_from<일시> 로 옮겨 보존한다(지우지 않는다).
  옮기기 전에 그 단계를 이 기계에서 돌 수 있는지 먼저 판정하고(환경 · Blender 구간 — 안 되면 아무것도 바꾸지 않고 종료 코드 2),
  run.json 의 from 에 계획(planned) → 이동 → 완료(done) 순서로 남긴다. 외형 트랙에서 채택된 리그(06_rig/*/character.json 의
  rig_dir)를 다시 만드는 --from(5-2 ~ 5-4b 포함)은 종료 코드 1. 예: S5 불합격 뒤 마스크를 다시 뽑기 --resume --from S2 --point x,y.
  이미 마친 단계라 쓰이지 않을 인자(--point · --keyframe · --force-keyframe · --until)는 조용히 무시하지 않고 종료 코드 1 + 맞는 명령 안내.
  이어받기(--resume · --run)는 run 의 트랙(run.json 의 track, 없으면 동작 · 외형 전용 마커 · motion_51)과 명령의 트랙(--motion)이
  다르면 아무것도 바꾸기 전에 종료 코드 1 + 맞는 명령 안내(2026-11-29~). 가를 증거가 없는 예전 run 은 명령을 따른다.
  5-1(2026-11-21~)은 BAKE 의 신장비에 쓰는 클립 T포즈 메쉬(05_smpl_mesh/<클립>/smpl_tpose.obj)를 만든다
  (--frame 0 — 10/26 · 11/02 생산 큐와 같은 호출). 이 변경 전에 만든 동작 run(run.json 에 motion_51 이 없다)은
  예전 단계 목록 그대로 돌고 5-1 을 건너뛴다 — BAKE 는 지금처럼 T포즈 메쉬, 없으면 bake.fallback_height 를 쓴다.

  G3(재투영 일관성, 2026-11-21~)는 S5 의 두 번째 판정이다 — gate_s5 PASS 뒤 S5 마커 전에 gate_g3.py 를 돌려
  PASS / CHECK 를 기록하고(run/gates/gate_g3_<시도>.json, run.json 의 g3) CHECK 면 구간과 할 일을 안내한다. 멈추지 않는다.
  이미 S5 를 마친 run 은 --resume 해도 G3 를 돌리지 않는다. G3 가 판정을 내지 못하면(입력 · 회귀 행렬 없음) 멈춘다.

  외형 트랙의 5-4b(경계 스무딩)는 06_rig/<캐릭터>/character.json 의 rig_build.source_sample 이 이 샘플이고
  rig_build.seam_smooth 가 있을 때만 돈다 (--character 로 직접 지정 가능). 설정이 없으면 지금과 똑같다.

  루트: 데이터는 PIPELINE_VOL(기본 /workspace) 의 data/ · logs/, 환경(micromamba)은 PIPELINE_ENV_ROOT
  (기본 = PIPELINE_VOL). 볼륨 Pod 는 둘 다 설정하지 않는다. 이미지 Pod 는 PIPELINE_VOL=/vol PIPELINE_ENV_ROOT=/workspace.
  다음 단계의 환경이 이 기계에 없으면(이미지 하나에 환경 하나) 그 자리에서 멈추고 알린다.

  구간 경계(pod → mac): 이 기계가 Blender 구간을 실행할 수 있으면 멈추지 않고 이어서 돈다 — 판정은
  blender_section_ready() 하나다: BLENDER 가 실행 파일이고, 실제로 한 번 띄워 glTF · FBX 애드온을 읽고
  (--python-exit-code + 표지 문자열 — Blender 는 스크립트가 죽어도 종료 코드 0 이다), 이 인터프리터에
  numpy · joblib 이 있을 것. 아니면 지금처럼 인계하고 종료 코드 2 로 끝나며 사유와 두 갈래(여기서 이어가기
  / 회수해서 이어가기)를 출력한다. mac 구간에서 시작할 때(--resume)도 첫 단계 전에 같은 판정을 한다.
  --section pod 를 주면 판정 없이 경계에서 멈춘다. GPU 단계의 환경 검사는 그대로다.
  --dry-run 도 이 판정은 한다 (Blender 를 한 번 띄운다 — 파이프라인 단계가 아니고 아무것도 쓰지 않는다).
  그래야 dry-run 이 실제 실행과 같은 분기를 보여 준다.

  외형 트랙에서 5-4b 설정을 찾지 못하면 "5-4b 설정 없음 — 건너뜀" 을 출력하고 run.json 에 남긴다.
  --character 를 명시했는데 그 설정에 rig_build.seam_smooth 가 없으면 멈춘다(종료 코드 1).

종료 코드: 0 성공 / 1 실패 / 2 사람 개입 필요

구간이 둘인 이유는 GPU 작업(Pod)과 Blender 작업(맥북)이 갈리기 때문이다. 같은 스크립트를
양쪽에서 돌리고 완료 마커로 이어받는다 — 실행 환경을 추정하지 않고, 마커가 가리키는
다음 단계가 이 기계에서 돌 수 없으면 그 자리에서 멈춘다.

게이트 불합격 뒤 자동 재시도는 S2 · S3 에만 있다 (설계 3절, S2_MAX_TRIES · G2_MAX_TRIES — 첫 시도 포함):
  S2  gate_s2 FAIL → 프롬프트 종류를 바꿔 다시 시도, 시도 최대 3회
      (1차 --point 가 있으면 그 점, 없으면 실루엣 6점 → 2차 실루엣 10점 → 3차 실루엣 상자 — s2_prompt())
  S3  gate_g2 FAIL → seed 를 바꿔 다시 생성, 시도 최대 2회 (seed 0 → 1, 앞 산출물은 _probe 로 보존)
  그 밖은 시도 1회 — gate_s5 · G2r 불합격, G1a 인계, G4 CHECK/FAIL 은 바로 사람 개입이다.
한도를 넘기면 사람 개입(종료 코드 2, exhausted()). 단계가 죽거나 산출물이 없으면 재시도 없이 종료 코드 1.
"""
import argparse
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import character_config  # noqa: E402

VOL = Path(os.environ.get("PIPELINE_VOL", "/workspace"))
# 환경 루트(micromamba) — 이미지 Pod 에서는 데이터 루트(/vol)와 갈린다. 미설정이면 현행과 같이 VOL.
ENV_ROOT = Path(os.environ.get("PIPELINE_ENV_ROOT", str(VOL)))
POD, MAC = "pod", "mac"

EXIT_OK, EXIT_FAIL, EXIT_HUMAN = 0, 1, 2


# ---------------------------------------------------------------- 단계 정의
# 설계 2절의 단계 정의표를 그대로 옮긴 것이다. 표에 있는 것만 여기 있고,
# 여기 없는 것은 v1 범위 밖이다 (설계 7절).
#
#   key      마커 파일 이름이자 단계 식별자
#   section  pod | mac — 어느 기계에서 도는가
#   env      micromamba 환경 이름. None 이면 환경 없이 실행한다
#            (맥북 구간은 Blender --background 나 시스템 python3 라 전부 None)
#   gate     이 단계 뒤에 돌릴 게이트. None 이면 게이트 없음
#   outputs  완료 판정에 쓰는 산출물. 마커가 있어도 이게 없으면 정지한다 (설계 5절)
STAGES = [
    dict(key="G0",   section=POD, env=None,       gate="self",
         desc="입력 검증 (프레임·fps·해상도 실측)"),
    dict(key="S2",   section=POD, env="sam2",     gate="gate_s2",
         desc="SAM2 분할·트래킹"),
    # 2026-10-08: S5 를 S3 앞으로 옮기고 G1a 를 단계로 세웠다. 키프레임을 고르는 데
    # WHAM pose(시선각·다리 움직임)가 필요해서다. 같은 Pod 에서 직렬로 도므로 순서를
    # 바꿔도 총 시간은 같다. G3 가 생기면 S5 와 G1a 사이에 들어간다 — 동작을 먼저
    # 확정해야 G3 재시도가 S3 를 무효화하지 않는다.
    dict(key="S5",   section=POD, env="wham",     gate="gate_s5",
         desc="WHAM 동작 복원 (게이트 gate_s5 트랙 연속성 + G3 재투영 일관성 — G3 는 기록 · 안내만)"),
    dict(key="G1a",  section=POD, env="wham",     gate=None,
         desc="키프레임 재선정 (마스크 + WHAM 시선각·다리 움직임)"),
    dict(key="S3",   section=POD, env="trellis2", gate="gate_g2",
         desc="TRELLIS.2 외형 복원"),
    dict(key="5-1",  section=POD, env="wham",     gate=None,
         desc="SMPL 메쉬 생성"),
    dict(key="5-2",  section=MAC, env=None,       gate=None,
         desc="TRELLIS-SMPL 정렬"),
    dict(key="5-3",  section=MAC, env=None,       gate=None,
         desc="아마추어 생성·바인딩"),
    dict(key="5-4",  section=MAC, env=None,       gate="gate_g2r",
         desc="웨이트 전이 (G2r 은 5-2~5-4 산출물을 모두 받는다)"),
    dict(key="5-5",  section=MAC, env=None,       gate=None,
         desc="WHAM pose 베이킹"),
    dict(key="FBX",  section=MAC, env=None,       gate=None,
         desc="Unity 반입용 FBX export"),
]
# 5-4b 는 캐릭터 설정(rig_build.seam_smooth)이 있는 샘플에서만 5-4 뒤에 끼운다 — stages_for().
STAGE_54B = dict(key="5-4b", section=MAC, env=None, gate=None,
                 desc="경계 스무딩 (character.json rig_build.seam_smooth 순서대로)")
# 동작 트랙: Pod 구간은 외형 트랙의 G0 · S2 · S5 · 5-1 을 그대로 쓰고, 맥 구간은 채택 리그에 굽는다.
# 5-1 은 2026-11-21 에 넣었다 — 그 전 run(motion_legacy)은 예전 목록 그대로다.
MOTION_MAC = [
    dict(key="BAKE", section=MAC, env=None, gate=None,
         desc="동작 굽기 (채택 리그 — bake_character.sh 한 편과 같은 순서)"),
    dict(key="G4", section=MAC, env=None, gate=None,
         desc="클립 품질 게이트 (늘어남 · 발 쓸기 · 바닥 — 역할표 · 수용 기록)"),
    dict(key="CLIPFBX", section=MAC, env=None, gate=None,
         desc="클립 FBX export (골격 + 동작)"),
]
STAGE_BY_KEY = {s["key"]: s for s in STAGES + [STAGE_54B] + MOTION_MAC}
G4_OK = ("PASS", "ACCEPTED", "EXEMPT", "N/A")


def stages_for(c):
    """이 실행의 단계 목록. 설정이 없는 외형 트랙은 STAGES 그대로다."""
    if c.get("track") == "motion":
        pod = ("G0", "S2", "S5") if c.get("motion_legacy") else ("G0", "S2", "S5", "5-1")
        return [STAGE_BY_KEY[k] for k in pod] + MOTION_MAC
    if c.get("seam_passes"):
        i = [s["key"] for s in STAGES].index("5-4") + 1
        return STAGES[:i] + [STAGE_54B] + STAGES[i:]
    return list(STAGES)

# G1a 는 2026-10-08 부터 단계다 (설계 10절 개정). S2 가 마스크만으로 1차 후보를 내고,
# S5 뒤의 G1a(select_keyframes.py)가 WHAM pose 로 다시 매긴다. 별도 gate_g1a.py 는
# 없다 — 판정(진행 / 사람에게 인계)을 단계 자신이 종료 코드로 낸다.


# ---------------------------------------------------------------- 경로
def data(*parts):
    return VOL.joinpath("data", *parts)


def motion_dir(c):
    return data(c["rig_dir"], "motions", c["name"])


def stage_outputs(key, name, c=None):
    """단계별 필수 산출물. 마커 검증(설계 5절 규칙 4)에 쓴다."""
    sam2 = data("02_sam2", name)
    rig = data("06_rig", name)
    if key == "5-4b":
        return [rig / "transferred_5-4b.blend", rig / "transferred_5-4b_chain.json"]
    if key == "BAKE":
        return [motion_dir(c) / "animated.blend"]
    if key == "G4":
        # gate_g4.py 는 역할표가 있으면 납품 이름(clip_roles 의 키)으로 판정 파일을 쓴다
        return [motion_dir(c) / "g4" / f"g4_{c['clip_key']}.json"]
    if key == "CLIPFBX":
        return [data("07_unity", c["character"], f"{c['character']}@{c['clip_key']}.fbx")]
    if key == "5-1" and c and c.get("track") == "motion":
        # 동작 트랙에서 5-1 의 쓸모는 T포즈 메쉬 하나다 (bake_clip.height_ratio)
        return [data("05_smpl_mesh", name, "smpl_tpose.obj")]
    return {
        "G0":  [],
        "S2":  [sam2 / "masks", sam2 / f"{name}_masked.mp4", sam2 / "keyframes"],
        "S5":  [data("04_wham", f"{name}_masked", "wham_output.pkl")],
        "G1a": [sam2 / "keyframes" / "candidates.json"],
        "S3":  [data("03_trellis2", name, f"{name}.glb")],
        "5-1": [data("05_smpl_mesh", name)],
        "5-2": [rig / "aligned.blend", rig / "aligned_params.json"],
        "5-3": [rig / "rigged.blend", rig / "rigged_params.json"],
        "5-4": [rig / "transferred.blend", rig / "transferred_params.json"],
        "5-5": [rig / "animated.blend"],
        "FBX": [data("07_unity", name, f"{name}_wham.fbx")],
    }[key]


# ---------------------------------------------------------------- run 폴더
class Run:
    """run_<샘플>_<일시>/ — 실행 기록만 담는다.

    산출물은 규약 경로(data/02_sam2/… 등)에 그대로 쓴다. run 폴더로 옮기면 기존
    절차와 게이트 인자 경로가 전부 깨진다 (설계 5절).
    """

    def __init__(self, root: Path, name: str):
        self.root, self.name = root, name
        # --dry-run 이면 True. 기록(마커 · 시도 · 메타)을 쓰지 않는다 — 2026-10-13 에 dry-run 이
        # 5-1.done 을 남겨, 이어진 실제 실행이 "마커는 있는데 산출물이 없다" 로 멈췄다.
        self.dry = False
        # --from 으로 다시 돌 단계. 실제 실행에서는 마커를 .superseded_ 로 옮기지만, dry-run 은 아무것도 옮기지 않으므로
        # 계획을 실제 실행과 같게 보이려고 이 집합의 단계를 "미완료" 로 본다.
        self.redo = set()
        self.done = root / "done"
        self.gates = root / "gates"
        self.logs = root / "logs"

    @classmethod
    def create(cls, name, video, runs_dir):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        r = cls(Path(runs_dir) / f"run_{name}_{stamp}", name)
        for d in (r.root, r.done, r.gates, r.logs):
            d.mkdir(parents=True, exist_ok=True)
        r.write_meta({"name": name, "video": str(video) if video else None,
                      "started": datetime.now().isoformat(timespec="seconds"),
                      "vol": str(VOL)})
        (r.root / "attempts.json").write_text("[]\n")
        return r

    @classmethod
    def latest(cls, name, runs_dir):
        # run_<샘플>_<YYYYMMDD>_<HHMMSS> 에 **정확히** 맞는 것만 본다. glob("run_<샘플>_*") 만
        # 쓰면 이름이 접두사인 다른 샘플의 run 이 걸린다 — 2026-10-12 에 walker_walk_02 를
        # 이어받으려다 walker_walk_02_f18 의 run 을 집었다 (마커·산출물 불일치로 멈춰 피해는 없었다).
        import re
        pat = re.compile(rf"run_{re.escape(name)}_\d{{8}}_\d{{6}}$")
        cands = sorted(p for p in Path(runs_dir).glob(f"run_{name}_*") if pat.match(p.name))
        if not cands:
            return None
        return cls(cands[-1], name)

    # --- 메타 ---
    def write_meta(self, d):
        if self.dry:
            return
        cur = self.meta()
        cur.update(d)
        (self.root / "run.json").write_text(json.dumps(cur, indent=2, ensure_ascii=False))

    def meta(self):
        f = self.root / "run.json"
        return json.loads(f.read_text()) if f.exists() else {}

    # --- 마커 ---
    # 규칙(설계 5절): 마커는 **게이트 PASS 까지 끝난 뒤에만** 쓴다. 단계는 돌았지만
    # 게이트가 FAIL 이면 쓰지 않는다 — 그래야 재개가 그 단계부터 다시 시작한다.
    def mark_done(self, key, outputs, elapsed_s):
        if self.dry:
            return
        (self.done / f"{key}.done").write_text(json.dumps({
            "stage": key,
            "finished": datetime.now().isoformat(timespec="seconds"),
            "elapsed_s": round(elapsed_s, 1),
            "outputs": [str(o) for o in outputs],
        }, indent=2, ensure_ascii=False))

    def is_done(self, key):
        return key not in self.redo and (self.done / f"{key}.done").exists()

    def marker(self, key):
        f = self.done / f"{key}.done"
        return json.loads(f.read_text()) if f.exists() else None

    # --- 시도 이력 ---
    def add_attempt(self, rec):
        if self.dry:
            return
        f = self.root / "attempts.json"
        hist = json.loads(f.read_text()) if f.exists() else []
        hist.append(rec)
        f.write_text(json.dumps(hist, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------- 실행
def build_cmd(env, argv):
    """환경이 지정돼 있으면 micromamba run 으로 감싼다.

    활성화 상태에 의존하지 않기 위해서다 — 오케스트레이터 자신이 어느 환경에서 돌든
    각 단계는 제 환경에서 실행된다.

    맥북 구간은 env=None 이다. Blender 는 --background 로 자체 python 을 쓰고
    convert_wham_npz.py 는 시스템 python3 을 쓴다 (2026-09-30 실측: 맥북에
    micromamba 자체가 없고 필요도 없다).
    """
    if env is None:
        # 환경 밖에서는 "python" 이 없을 수 있다 — 맥북에는 python3 만 있다.
        # 지금 이 스크립트를 돌리는 인터프리터를 그대로 쓴다.
        if argv and argv[0] in ("python", "python3"):
            return [sys.executable] + argv[1:]
        return argv
    mm = str(ENV_ROOT / "micromamba" / "bin" / "micromamba")
    return [mm, "run", "-n", env] + argv


def run_cmd(argv, log_path, dry):
    if dry:
        print(f"    $ {' '.join(shlex.quote(a) for a in argv)}")
        return 0
    with open(log_path, "w") as f:
        try:
            return subprocess.run(argv, stdout=f, stderr=subprocess.STDOUT).returncode
        except FileNotFoundError as e:
            # 실행 파일이 없다 — traceback 대신 사유를 남기고 127(셸 관례)을 돌려준다.
            # 1 을 쓰지 않는 이유: 게이트 규약에서 1 은 FAIL 판정이라 "게이트가 없다" 가 불합격으로 읽힌다.
            msg = f"[오류] 실행 파일을 찾지 못했다: {argv[0]} ({e.strerror})"
            f.write(msg + "\n")
            print(f"    {msg}")
            return 127


# ---------------------------------------------------------------- 명령 조립
# 각 단계가 실제로 무엇을 부르는지. RUNBOOK 의 명령을 그대로 옮긴 것이고,
# 인자 이름은 CONVENTIONS 2 의 CLI 규약을 따른다.
BLENDER = os.environ.get("BLENDER", "/Applications/Blender4.5.app/Contents/MacOS/Blender")
BLENDER_MARK = "V2UA_BLENDER_OK"
BLENDER_PROBE_TIMEOUT_S = 120
# mac 구간의 python3 단계(5-5 선행 convert_wham_npz · 5-4b · BAKE)가 이 인터프리터로 돈다 (build_cmd)
MAC_PY_MODULES = ("numpy", "joblib")
_ready_cache = None


def blender_section_ready():
    """이 기계가 Blender(mac) 구간을 실행할 수 있는가 → (bool, 사유). 한 프로세스에서 한 번만 판정한다.

    파일이 있다는 것만으로는 부족하다 — 2026-11-20 Pod 에서 실행 파일은 있었지만 libSM 이 없어 127 로 죽었다.
    그래서 실제로 띄운다. Blender 는 --python 스크립트가 예외로 죽어도 0 을 내므로 --python-exit-code 와
    표지 문자열을 함께 본다.
    """
    global _ready_cache
    if _ready_cache is None:
        _ready_cache = _probe_blender_section()
    return _ready_cache


def _probe_blender_section():
    src = "BLENDER" if "BLENDER" in os.environ else "BLENDER 미지정 — 기본 경로"
    if not (os.path.isfile(BLENDER) and os.access(BLENDER, os.X_OK)):
        return False, f"Blender 실행 파일이 없다: {BLENDER} ({src})"
    probe = [BLENDER, "--background", "--factory-startup", "--python-exit-code", "1",
             "--python-expr", f"import io_scene_gltf2, io_scene_fbx; print({BLENDER_MARK!r})"]
    try:
        r = subprocess.run(probe, capture_output=True, text=True, timeout=BLENDER_PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return False, f"Blender 기동이 {BLENDER_PROBE_TIMEOUT_S}초 안에 끝나지 않았다: {BLENDER}"
    except OSError as e:
        return False, f"Blender 를 실행하지 못했다: {BLENDER} ({e.strerror})"
    if r.returncode != 0 or BLENDER_MARK not in r.stdout:
        lines = [x for x in (r.stderr + "\n" + r.stdout).splitlines() if x.strip()]
        tail = lines[-1].strip()[:200] if lines else "(출력 없음)"
        return False, f"Blender 기동 실패 (종료 코드 {r.returncode}): {tail}"
    missing = [m for m in MAC_PY_MODULES if importlib.util.find_spec(m) is None]
    if missing:
        return False, f"{' · '.join(missing)} 없음: {sys.executable}"
    return True, f"Blender 실행 확인: {BLENDER}"


def scripts_dir():
    return Path(__file__).resolve().parent


def blender(script, *args):
    return [BLENDER, "--background", "--python", str(scripts_dir() / script), "--", *args]


def wham_pkl(name):
    """하류가 읽을 WHAM pkl. 이어 붙인 것(stitch_wham_tracks.py)이 있으면 그것, 없으면 원본."""
    d = data("04_wham", f"{name}_masked")
    st = d / "wham_output_stitched.pkl"
    return st if st.exists() else d / "wham_output.pkl"


def stage_command(key, c):
    """단계 → 실행할 argv. c 는 실행 맥락(ctx)."""
    n, S = c["name"], scripts_dir()
    sam2, rig = data("02_sam2", n), data("06_rig", n)
    if key == "G0":
        return None                                   # 자체 처리 (probe_input)
    if key == "S2":
        cmd = ["python", str(S / "run_sam2.py"), "--video", str(c["video"]),
               "--out", str(sam2)]
        if c.get("s2_prompt"):
            cmd += ["--prompt", c["s2_prompt"]]
        if c.get("s2_prompt", "point") == "point" and c.get("point"):
            cmd += ["--point", c["point"]]
        return cmd
    if key == "S3":
        return ["python", str(S / "run_trellis2.py"), "--image", str(c["keyframe"]),
                "--out", str(data("03_trellis2", n)), "--name", n,
                "--seed", str(c.get("seed", 0))]
    if key == "S5":
        return ["bash", str(S / "run_wham.sh"), str(sam2 / f"{n}_masked.mp4")]
    if key == "G1a":
        cmd = ["python", str(S / "select_keyframes.py"), "--sam2-dir", str(sam2),
               "--video", str(c["video"]),
               "--wham-pkl", str(wham_pkl(n))]
        if c.get("force_keyframe"):
            cmd.append("--allow-closed-legs")
        return cmd
    if key == "5-1":
        # 동작 트랙은 키프레임이 없다 — T포즈 메쉬는 frame 과 무관하고(평균 betas), 10/26 · 11/02 생산 큐가
        # --frame 0 으로 불렀다. 외형 트랙은 S3 에 넣은 키프레임과 같은 번호다 (RUNBOOK 5-1).
        frame = "0" if c.get("track") == "motion" else str(c["frame"])
        cmd = ["python", str(S / "generate_smpl_mesh.py"),
               "--pkl", str(wham_pkl(n)),
               "--frame", frame, "--name", n]
        # 스크립트 기본 출력은 /workspace/data/05_smpl_mesh 다. 데이터 루트가 다를 때만 넘긴다
        # (미설정이면 명령이 현행과 바이트까지 같다 — 루트 분리, 2026-11-06).
        if data("05_smpl_mesh") != Path("/workspace/data/05_smpl_mesh"):
            cmd += ["--out", str(data("05_smpl_mesh"))]
        return cmd
    if key == "5-2":
        return blender("align_smpl_to_trellis.py",
                       "--trellis", str(data("03_trellis2", n, f"{n}.glb")),
                       "--smpl", str(data("05_smpl_mesh", n, f"smpl_frame{c['frame']}.obj")),
                       "--out", str(rig / "aligned.blend"))
    if key == "5-3":
        return blender("create_smpl_armature.py",
                       "--blend", str(rig / "aligned.blend"),
                       "--joints", str(data("05_smpl_mesh", n, f"joints_frame{c['frame']}.json")),
                       "--out", str(rig / "rigged.blend"))
    if key == "5-4":
        return blender("transfer_weights.py",
                       "--blend", str(rig / "rigged.blend"),
                       "--out", str(rig / "transferred.blend"))
    if key == "5-4b":
        return ["python3", str(S / "seam_smooth_chain.py"), "--config", str(c["config_path"]),
                "--blend", str(rig / "transferred.blend"),
                "--out", str(rig / "transferred_5-4b.blend")]
    if key == "BAKE":
        return ["python3", str(S / "bake_clip.py"), "--data", str(data()),
                "--character", c["character"], "--clip", n]
    if key == "G4":
        m = motion_dir(c)
        return blender("gate_g4.py", "--blend", str(m / "animated.blend"), "--clip", n,
                       "--roles", str(c["roles_path"]), "--out", str(m / "g4"))
    if key == "CLIPFBX":
        return blender("export_unity_fbx.py", "--blend", str(motion_dir(c) / "animated.blend"),
                       "--out", str(stage_outputs("CLIPFBX", n, c)[0]),
                       "--armature-only", "--take-name", c["clip_key"])
    if key == "5-5":
        # 5-4b 가 돈 샘플은 스무딩한 리그에 굽는다
        return blender("apply_wham_pose.py",
                       "--blend", str(rig / ("transferred_5-4b.blend" if c.get("seam_passes")
                                             else "transferred.blend")),
                       "--npz", str(rig / "wham_pose.npz"),
                       "--out", str(rig / "animated.blend"),
                       "--frame", str(c["frame"]))
    if key == "FBX":
        return blender("export_unity_fbx.py",
                       "--blend", str(rig / "animated.blend"),
                       "--out", str(data("07_unity", n, f"{n}_wham.fbx")))
    raise KeyError(key)


def pre_command(key, c):
    """단계 앞에 먼저 돌려야 하는 것. 없으면 None."""
    if key == "5-5":
        # wham_output.pkl -> wham_pose.npz (RUNBOOK 5-5)
        return ["python3", str(scripts_dir() / "convert_wham_npz.py"),
                "--pkl", str(wham_pkl(c["name"])),
                "--out", str(data("06_rig", c["name"], "wham_pose.npz"))]
    return None


def gate_command(key, c, run: "Run", tag):
    """단계 뒤 게이트 → argv. 판정 JSON 은 run/gates/ 에 쌓는다."""
    n, S = c["name"], scripts_dir()
    out = run.gates
    if key == "S2":
        cmd = ["python", str(S / "gate_s2.py"),
               "--masks", str(data("02_sam2", n, "masks")),
               "--out", str(out), "--name", f"{n}_{tag}"]
        if c.get("frames"):
            # G0 가 실측한 프레임 수. 없으면 붙이지 않는다 (0 을 넘기면 오판한다).
            cmd += ["--frames", str(c["frames"])]
        sil = data("02_sam2", n, "silhouette0.png")
        if Path(sil).exists():
            cmd += ["--silhouette", str(sil)]          # 부위 분포 판정 (2026-10-12)
        return cmd
    if key == "S5":
        if not c.get("frames"):
            # 프레임 수 없이는 "클립 전체를 덮었는가" 를 판정할 수 없다. 추측하지 않는다.
            raise SystemExit("[오류] S5 게이트에 G0 프레임 수가 없다 (run.json 의 frames)")
        return ["python", str(S / "gate_s5.py"),
                "--pkl", str(wham_pkl(n)),
                "--frames", str(c["frames"]),
                "--out", str(out), "--name", f"{n}_{tag}"]
    if key == "S3":
        return ["python", str(S / "gate_g2.py"),
                "--glb", str(data("03_trellis2", n, f"{n}.glb")),
                "--out", str(out), "--name", f"{n}_{tag}"]
    if key == "5-4":
        # G2r 은 5-2·5-3·5-4 산출물을 모두 받는다 (설계 8절 ①).
        rig = data("06_rig", n)
        cmd = ["python", str(S / "gate_g2r.py"),
               "--params", str(rig / "aligned_params.json"),
               "--out", str(out), "--name", f"{n}_{tag}"]
        for flag, src, field in [("--joint-dist", "rigged_params.json", "joint_dist"),
                                 ("--fallback-pct", "transferred_params.json", "fallback_pct"),
                                 ("--unassigned-pct", "transferred_params.json", "unassigned_pct")]:
            f = rig / src
            if f.exists():
                cmd += [flag, str(json.loads(f.read_text())[field])]
        # 폴백 분포 — G2r 이 폴백 총량과 무관하게 이것으로 분포를 판정한다.
        if (rig / "transferred_params.json").exists():
            cmd += ["--transferred", str(rig / "transferred_params.json")]
        return cmd
    return None


# ---------------------------------------------------------------- G0 (자체 게이트)
G0_FRAMES = (90, 600)
G0_FPS = (24, 30)
G0_MIN_HEIGHT = 720


def probe_input(video, dry):
    """ffprobe 로 실측한다. 표기를 믿지 않는다 (RUNBOOK 0절 흔한 실패)."""
    if dry:
        return {"dry": True}, []
    q = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=nb_read_frames,avg_frame_rate,width,height",
         "-of", "json", str(video)]
    r = subprocess.run(q, capture_output=True, text=True)
    if r.returncode != 0:
        return None, [f"ffprobe 실패: {r.stderr.strip()[:200]}"]
    st = json.loads(r.stdout)["streams"][0]
    num, den = (st["avg_frame_rate"].split("/") + ["1"])[:2]
    m = {"frames": int(st["nb_read_frames"]), "fps": round(int(num) / int(den), 2),
         "width": int(st["width"]), "height": int(st["height"])}
    bad = []
    if not (G0_FRAMES[0] <= m["frames"] <= G0_FRAMES[1]):
        bad.append(f"프레임 {m['frames']} 이 {G0_FRAMES[0]}-{G0_FRAMES[1]} 밖")
    if not (G0_FPS[0] <= m["fps"] <= G0_FPS[1]):
        bad.append(f"fps {m['fps']} 가 {G0_FPS[0]}-{G0_FPS[1]} 밖")
    if m["height"] < G0_MIN_HEIGHT:
        bad.append(f"세로 {m['height']}px 가 {G0_MIN_HEIGHT} 미만")
    return m, bad


# ---------------------------------------------------------------- 재시도 전략
# 설계 3절. 상한은 제안값이고 근거는 설계 문서에 있다.
S2_MAX_TRIES, G2_MAX_TRIES = 3, 2

# 2026-10-12 변경 — 점 하나의 위치를 바꿔 가며 재시도하던 것을, 프롬프트의 **종류**를
# 바꾸는 것으로 고쳤다. 점 하나는 옷이 여러 겹인 캐릭터에서 한 겹만 잡는다: listener_walk_fwd
# 가 중앙 · 위 · 아래 세 점 모두 부분 선택이었고(커버리지 11.1 · 11.1 · 11.7%), 손으로 찍은
# 6점은 전신(43.7%)을 잡았다. 점은 첫 프레임 실루엣에서 자동으로 고른다 (silhouette.py).
#   1차 auto6  — 실루엣 6개 높이에 한 점씩
#   2차 auto10 — 어깨 · 골반 줄에 좌우 점 추가
#   3차 box    — 실루엣 bbox
# 그래도 불합격이면 사람에게 넘긴다. 사용자가 --point 를 주면 1차에 그것을 쓴다.
S2_PROMPTS = ["auto6", "auto10", "box"]


def s2_prompt(try_n, c):
    """시도 번호 → (프롬프트 종류, 설명). 1번은 사용자 지정 좌표가 있으면 그것."""
    if try_n == 1 and c.get("user_point"):
        return "point", f"지정 좌표 {c['user_point']}"
    mode = S2_PROMPTS[min(try_n - 1, len(S2_PROMPTS) - 1)]
    return mode, {"auto6": "실루엣 6점", "auto10": "실루엣 10점", "box": "실루엣 상자"}[mode]


def preserve_probe(path: Path, tag, dry):
    """실패 산출물을 지우지 않고 _probe 로 옮긴다.

    9/10 교훈 — listener 1·2차가 rm -rf 로 사라져 게이트 시험을 만들지 못했다.
    실패 산출물은 게이트 시험지이고 재생성에 비용이 든다.
    """
    if not path.exists():
        return None
    dst = path.with_name(f"{path.name}_probe{tag}")
    print(f"    보존: {path.name} → {dst.name}")
    if not dry:
        if dst.exists():
            return str(dst)
        path.rename(dst)
    return str(dst)


# ---------------------------------------------------------------- 재개 판정
def has_output(p) -> bool:
    """산출물이 실제로 있는가. 빈 폴더는 없는 것으로 본다."""
    p = Path(p)
    if not p.exists():
        return False
    return any(p.iterdir()) if p.is_dir() else True


def resume_point(run: Run, name, section_filter=None, stages=None, c=None):
    """어디서부터 시작할지 정한다. (시작 단계, 건너뛴 목록, 문제) 를 돌려준다.

    설계 5절 규칙 4 — 마커는 있는데 산출물이 없으면 **정지한다.** 조용히 다시
    돌리지 않는다. 어느 쪽이 맞는 상태인지는 사람이 정해야 한다 (회수 누락일 수도,
    산출물 삭제일 수도 있다).
    """
    skipped = []
    for s in (stages if stages is not None else STAGES):
        if section_filter and s["section"] != section_filter:
            continue
        if not run.is_done(s["key"]):
            return s, skipped, None
        missing = [p for p in stage_outputs(s["key"], name, c) if not has_output(p)]
        if missing:
            return None, skipped, {
                "stage": s["key"],
                "reason": "마커는 있는데 산출물이 없다",
                "missing": [str(m) for m in missing],
            }
        skipped.append(s["key"])
    return None, skipped, None


# ---------------------------------------------------------------- 다시 돌기 (--from, 2026-11-26)
# 종료 코드 2 뒤의 조치가 명령 하나가 되게 한다. 지우지 않는다 — 마커는 .superseded_<일시>, 산출물은 <이름>_from<일시> 로 옮긴다
# (실패 산출물은 게이트 시험지다 — 9/10 교훈 · preserve_probe 와 같은 원칙). 보존본을 자동으로 지우는 기능은 두지 않는다.
RIG_STAGES = ("5-2", "5-3", "5-4", "5-4b")       # 외형 트랙에서 06_rig/<샘플>/ 의 리그 파일을 바꾸는 단계


def from_units(key, name, c):
    """--from 으로 다시 돌 단계 key 가 덮어쓸 자리 — 옮겨 보존할 단위. 선언 산출물(stage_outputs)이 기본이고,
    S5 는 tracking_results.pth 까지 덮이므로 WHAM 출력 폴더째, S3 는 재시도 보존(preserve_probe)과 같이 TRELLIS 폴더째 옮긴다.
    BAKE 는 animated.blend 파일만 — 굽기 폴더의 고정 npz 표지(track_select.json · blend_seam.json)는 그대로 둔다."""
    if key == "S5":
        return [data("04_wham", f"{name}_masked")]
    if key == "S3":
        return [data("03_trellis2", name)]
    return [Path(p) for p in stage_outputs(key, name, c)]


def _size(p: Path):
    if p.is_dir():
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return p.stat().st_size


def resume_hint(a, c, extra=""):
    """이어받기 명령 한 줄 (동작 트랙이면 --motion --character 포함)."""
    return resume_cmd(a, c) + (f" {extra}" if extra else "")


def unused_args(a, c, keys, run: "Run"):
    """이미 완료라 쓰이지 않을 인자 — 조용히 무시하지 않는다. (메시지, 안내 명령) 또는 None.
    run.redo 가 반영된 is_done 으로 본다 — --from 으로 다시 돌 단계는 '돈다'."""
    motion = c.get("track") == "motion"
    runs = lambda k: k in keys and not run.is_done(k)
    if a.until and a.until not in keys:
        return (f"--until {a.until} — 이 트랙의 단계가 아니다 (단계: {' · '.join(keys)})", None)
    if a.until and not runs(a.until):
        return (f"--until {a.until} — 그 단계는 이미 마쳤다. 다시 돌리려면 --from 을 함께 준다",
                resume_hint(a, c, f"--from {a.until} --until {a.until}"))
    if a.point and not runs("S2"):
        return ("--point 는 S2 를 돌 때만 쓰인다 — 이 run 은 S2 를 이미 마쳤다(마스크를 다시 뽑지 않는다)",
                resume_hint(a, c, f"--from S2 --point {a.point}"))
    if a.force_keyframe:
        if motion:
            return ("--force-keyframe 는 외형 트랙(G1a)에서만 쓰인다 — 동작 트랙에는 키프레임 선정이 없다", None)
        if not runs("G1a"):
            return ("--force-keyframe 는 G1a 를 돌 때만 쓰인다 — 이 run 은 G1a 를 이미 마쳤다",
                    resume_hint(a, c, "--from G1a --force-keyframe"))
    if a.keyframe:
        if motion:
            return ("--keyframe 은 외형 트랙(S3)에서만 쓰인다 — 동작 트랙에는 키프레임이 없다", None)
        if not runs("S3"):
            # S3 를 건너뛰고 뒤 단계(5-1 · 5-2 · 5-3)만 새 프레임으로 돌면 메쉬와 SMPL 자세가 서로 다른 프레임이 된다
            return ("--keyframe 은 S3 를 돌 때만 쓰인다 — 이 run 은 S3 를 이미 마쳤다(메쉬와 SMPL 프레임이 어긋난다)",
                    resume_hint(a, c, f"--from S3 --keyframe {a.keyframe}"))
    return None


def adopted_by(name):
    """06_rig/*/character.json 중 rig_dir 이 06_rig/<name> 인 캐릭터 — 이 리그를 채택해 클립을 굽고 있다."""
    out = []
    for f in sorted(data("06_rig").glob("*/character.json")):
        try:
            cfg = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if cfg.get("rig_dir") == f"06_rig/{name}":
            out.append((cfg.get("character", f.parent.name), f))
    return out


MOTION_ONLY = ("BAKE", "G4", "CLIPFBX")
APPEARANCE_ONLY = ("G1a", "S3", "5-2", "5-3", "5-4", "5-4b", "5-5", "FBX")   # 5-1 은 11/21 부터 두 트랙 공통


def run_track(run: "Run"):
    """이어받는 run 의 트랙 — (트랙 | None, 근거). 읽기만 한다(예전 run 의 run.json 에 써 넣지 않는다).
    a. run.json 의 track  b. 없으면 증거 — motion_51 표지 · 동작 전용 마커(superseded 포함) / 외형 전용 마커
    c. 증거가 없으면 None — 명령을 따른다(추측하지 않는다). 양쪽 증거가 다 있으면 "mixed"."""
    t = run.meta().get("track")
    if t in ("motion", "appearance"):
        return t, "run.json 의 track"
    names = {f.name.split(".done")[0] for f in run.done.glob("*.done*")} if run.done.is_dir() else set()
    mo = sorted(names & set(MOTION_ONLY)) + (["motion_51 표지"] if run.meta().get("motion_51") else [])
    ap = sorted(names & set(APPEARANCE_ONLY))
    if mo and ap:
        return "mixed", f"동작 증거 {', '.join(mo)} · 외형 증거 {', '.join(ap)}"
    if mo:
        return "motion", "동작 증거 " + ", ".join(mo)
    if ap:
        return "appearance", "외형 마커 " + ", ".join(ap)
    return None, ""


def track_mismatch(a, run: "Run"):
    """run 의 트랙과 명령의 트랙이 다르면 (사유, 올바른 명령). 같거나 가를 증거가 없으면 None."""
    t, why = run_track(run)
    want = "motion" if a.motion else "appearance"
    if t is None or t == want:
        return None
    tail = f"--name {a.name} " + (f"--run {a.run}" if a.run else "--resume") + (f" --from {a.from_stage}" if a.from_stage else "")
    if t == "mixed":
        return f"이 run 은 동작 · 외형 증거가 함께 있어 트랙을 정할 수 없다 ({why}) — run 폴더를 사람이 확인한다", None
    if t == "motion":
        ch = run.meta().get("character") or "<캐릭터>"
        return (f"이 run 은 동작 트랙이다 ({why}) — --motion 없이 이어받으면 외형 트랙 단계로 돈다",
                f"python scripts/orchestrate.py --motion --character {ch} {tail}")
    return (f"이 run 은 외형 트랙이다 ({why}) — --motion 으로 이어받으면 동작 트랙 단계로 돈다",
            f"python scripts/orchestrate.py {tail}")


def from_precheck(s):
    """--from 의 첫 단계를 이 기계에서 돌 수 있는가 — run_stage · main 의 기존 정지 조건과 같은 검사.
    (ok, 사유). 아무것도 쓰지 않는다 (attempts.json 기록도 하지 않는다 — 바꾸기 전 판정이다)."""
    envs = ENV_ROOT / "micromamba" / "envs"
    # run_stage 의 정지 조건(envs.is_dir() 단서)보다 엄격하다 — 환경 폴더 자체가 없는 기계(맥)도 실행 불가로 본다.
    # 그 단서를 그대로 쓰면 맥에서 --from S2 가 판정을 통과해 마커 · 산출물을 옮긴 뒤 S2 실행에서
    # micromamba 를 못 찾아 실패했다(2026-11-29 시험 볼륨 실측, 종료 코드 1 · 원래 자리가 빈다).
    if s["env"] and not (envs / s["env"]).is_dir():
        where = envs if envs.is_dir() else f"{envs} — 환경 폴더 자체가 없다"
        return False, f"{s['key']} 는 {s['env']} 환경에서 돈다 — 이 기계({where})에 없다"
    if s["section"] == MAC:
        ok, why = blender_section_ready()
        if not ok:
            return False, f"{s['key']} 는 Blender 구간인데 이 기계에서 실행할 수 없다 — {why}"
    return True, ""


def from_plan(run: "Run", name, c, redo_keys):
    """무효화할 마커 · 옮길 산출물(원래 → 보존) 목록. 아무것도 바꾸지 않는다."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    markers = [(run.done / f"{k}.done", run.done / f"{k}.done.superseded_{stamp}")
               for k in redo_keys if (run.done / f"{k}.done").exists()]
    moves, seen = [], set()
    for k in redo_keys:
        for p in from_units(k, name, c):
            p = Path(p)
            # 앞 단위(예: S2 의 keyframes 폴더) 안에 있는 것은 그 폴더와 함께 옮겨진다
            if not p.exists() or p in seen or any(q in p.parents for q in seen):
                continue
            seen.add(p)
            moves.append((k, p, p.with_name(f"{p.name}_from{stamp}")))
    return stamp, markers, moves


def apply_from(run: "Run", a, c, redo_keys, dry):
    """--from 실행. 순서: run.json 에 계획(planned) → 마커 · 산출물 이동 → 완료(done) 표시 → attempts.json.
    중간에 죽으면 run.json 의 planned 기록과 실제 파일을 대조해 상태를 읽을 수 있다."""
    stamp, markers, moves = from_plan(run, a.name, c, redo_keys)
    print(f"\n[--from {a.from_stage}] {'계획 (dry-run — 아무것도 옮기지 않는다)' if dry else '다시 돌기 준비'}")
    print(f"  무효화할 마커: {', '.join(m[0].name for m in markers) or '(없음)'}")
    if markers:
        print(f"    → done/<단계>.done.superseded_{stamp} 로 옮긴다")
    print("  옮길 산출물 (보존):" if moves else "  옮길 산출물: (없음)")
    for k, src, dst in moves:
        print(f"    [{k}] {src} → {dst.name}")
    print(f"  다시 돌 단계: {' → '.join(redo_keys)}")
    if dry:
        return
    entry = {"stage": a.from_stage, "at": datetime.now().isoformat(timespec="seconds"), "status": "planned",
             "redo": list(redo_keys), "markers": [[str(s), str(d)] for s, d in markers],
             "moves": [[str(s), str(d)] for _, s, d in moves]}
    hist = run.meta().get("from") or []
    run.write_meta({"from": hist + [entry]})
    for src, dst in markers:
        src.rename(dst)
    sizes = []
    for k, src, dst in moves:
        n = _size(src)
        src.rename(dst)
        sizes.append(n)
        print(f"    옮김: {dst}  ({n:,} B)")
    entry.update(status="done", sizes=sizes)
    run.write_meta({"from": hist + [entry]})
    run.add_attempt({"stage": a.from_stage, "verdict": "FROM(사람 지시)", "redo": list(redo_keys),
                     "markers": [str(d) for _, d in markers], "moves": [[str(s), str(d)] for _, s, d in moves],
                     "at": entry["at"]})


# ---------------------------------------------------------------- main
def parse_args():
    ap = argparse.ArgumentParser(description="파이프라인 오케스트레이터 (v1 골격)")
    ap.add_argument("--video", help="입력 영상 (첫 실행에 필수)")
    ap.add_argument("--name", required=True, help="샘플명")
    ap.add_argument("--resume", action="store_true", help="최신 run 을 이어받는다")
    ap.add_argument("--run", help="이어받을 run 폴더를 직접 지정")
    ap.add_argument("--runs-dir", default=None,
                    help="run 폴더 위치. 기본 <vol>/data/runs")
    ap.add_argument("--point", help="S2 시작 좌표 'x,y' (기본: 프레임 중앙)")
    ap.add_argument("--keyframe", help="S3 에 넣을 키프레임 PNG (기본: G1a 재선정 1위). "
                                       "파일명에 _f<프레임번호> 가 있어야 한다")
    ap.add_argument("--force-keyframe", action="store_true",
                    help="G1a 인계(다리 벌린 프레임 없음 + 다리 움직임)를 강행한다")
    ap.add_argument("--section", choices=[POD, MAC],
                    help="이 구간만 돈다 (기본: 마커가 가리키는 다음 단계부터)")
    ap.add_argument("--until", metavar="STAGE",
                    help="이 단계까지만 돌고 멈춘다 (단계별 확인용, 예: 5-2)")
    ap.add_argument("--from", dest="from_stage", metavar="STAGE",
                    help="이 단계부터 다시 돈다 (--resume · --run 과 함께). 그 단계와 뒤 단계의 마커는 "
                         "done/<단계>.done.superseded_<일시> 로, 산출물은 <이름>_from<일시> 로 옮겨 보존한다 "
                         "(예: 역할표 · 리그를 고친 뒤 --from BAKE, 마스크를 다시 뽑을 때 --from S2 --point x,y)")
    ap.add_argument("--dry-run", action="store_true",
                    help="실행할 명령과 분기만 출력한다")
    ap.add_argument("--motion", action="store_true",
                    help="동작 트랙 — 클립을 --character 의 채택 리그에 굽는다 (G0 · S2 · S5 · 5-1 → BAKE · G4 · CLIPFBX)")
    ap.add_argument("--character", help="캐릭터 (06_rig/<캐릭터>/character.json). 동작 트랙에 필수, "
                                        "외형 트랙은 rig_build.source_sample 로 찾는다")
    return ap.parse_args()


def track_context(a):
    """트랙 · 캐릭터 설정에서 나오는 실행 맥락. 설정이 없는 외형 트랙은 빈 dict (현행과 같다)."""
    cc = character_config
    if a.motion:
        if not a.character:
            raise cc.ConfigError("--motion 에는 --character 가 필요하다")
        cfg, cpath = cc.load(data(), a.character)
        roles, rpath = cc.load_roles(data(), a.character)
        key, entry = cc.resolve_clip(roles, a.name)
        if key is None:
            raise cc.ConfigError(f"역할표에 클립이 없다: {a.name} ({rpath}) — 항목(source · role · "
                                 "bake.ground_align)을 먼저 적는다")
        return dict(track="motion", character=a.character, config_path=cpath, roles_path=rpath,
                    rig_dir=cfg["rig_dir"], clip_key=key)
    if a.character:
        cfg, cpath = cc.load(data(), a.character)
        src = (cfg.get("rig_build") or {}).get("source_sample")
        if src != a.name:
            raise cc.ConfigError(f"{cpath} 의 rig_build.source_sample({src}) 이 이 샘플({a.name})이 아니다")
        if not cc.seam_passes(cfg):
            # 명시한 의도를 조용히 무시하지 않는다 (2026-11-21 전까지는 5-4b 없이 지나갔다)
            raise cc.ConfigError(f"--character {a.character} 를 지정했는데 {cpath} 에 rig_build.seam_smooth 가 없다 "
                                 "— 5-4b 없이 돌리려면 --character 를 빼라")
    else:
        cfg, cpath = cc.find_by_source_sample(data(), a.name)
    passes = cc.seam_passes(cfg)
    if not passes:
        # 설정이 없는 샘플 — 5-4b 를 건너뛴다. 조용히 지나가지 않고 사유를 남긴다 (main 이 출력 · run.json 기록)
        why = (f"{cpath} 에 rig_build.seam_smooth 가 없다" if cpath else
               f"rig_build.source_sample = {a.name} 인 character.json 이 없다 ({data('06_rig')})")
        return dict(seam_skip=why)
    return dict(character=cfg["character"], config_path=cpath, seam_passes=passes)


def main():
    a = parse_args()
    runs_dir = Path(a.runs_dir) if a.runs_dir else data("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    # --- run 폴더 확보 ---
    if a.from_stage and not (a.run or a.resume):
        print("[오류] --from 은 이어받는 run 에서만 쓴다 — --resume 또는 --run <폴더> 와 함께 준다")
        return EXIT_FAIL
    if a.run:
        run = Run(Path(a.run), a.name)
        if not run.root.exists():
            print(f"[오류] run 폴더가 없다: {run.root}")
            return EXIT_FAIL
    elif a.resume:
        run = Run.latest(a.name, runs_dir)
        if run is None:
            print(f"[오류] 이어받을 run 이 없다: {runs_dir}/run_{a.name}_*")
            return EXIT_FAIL
    else:
        if not a.video:
            print("[오류] 첫 실행에는 --video 가 필요하다 (이어받으려면 --resume)")
            return EXIT_FAIL
        run = Run.create(a.name, a.video, runs_dir)
    created = not (a.run or a.resume)
    run.dry = a.dry_run

    print(f"run: {run.root}")
    print(f"샘플: {a.name}   모드: {'dry-run' if a.dry_run else '실행'}")

    # --- 바꾸기 전 판정 ①: run 의 트랙 = 명령의 트랙 (2026-11-29) — --from 여부와 무관하게 이어받기 전체.
    # 11/29 맥 사본에서 --motion 을 빠뜨린 --from S2 가 동작 run 을 외형 트랙으로 보고 05_smpl_mesh 까지 옮겼다.
    # 캐릭터 설정 읽기(track_context)보다 먼저 — 설정 오류가 이 사유를 가리지 않게.
    if not created:
        bad = track_mismatch(a, run)
        if bad:
            msg, hint = bad
            print(f"[오류] {msg}")
            if hint:
                print(f"  이어받으려면:\n    {hint}")
            return EXIT_FAIL

    try:
        track = track_context(a)
    except character_config.ConfigError as e:
        print(f"[오류] 캐릭터 설정: {e}")
        return EXIT_FAIL
    if track.get("track") == "motion":
        # 5-1 이 들어가기 전(2026-11-21)에 만든 run 은 예전 단계 목록 그대로 — 맥에서 --resume 할 때 Pod 단계(5-1)가
        # "미완료" 로 잡혀 멈추지 않게 한다. 새 run 은 만들 때 run.json 에 motion_51 을 남긴다(dry-run 은 쓰지 않고
        # 이 실행 안에서만 새 run 으로 본다). 예전 run 은 "표지 없이 S5 까지 끝난 run" 이다 — 그 전 단계에서 멈춘
        # run(dry-run 이 남긴 빈 run 포함)은 아직 Pod 구간이 남았으니 새 목록으로 이어 돌고 표지를 남긴다.
        flagged = bool(run.meta().get("motion_51"))
        track["motion_legacy"] = not created and not flagged and run.is_done("S5")
    stages = stages_for(track)
    keys = [s["key"] for s in stages]

    # --- 바꾸기 전 판정 (2026-11-26) — 여기서 멈추면 run 폴더 · 산출물은 한 바이트도 바뀌지 않는다 ---
    redo_keys = []
    if a.from_stage:
        if a.from_stage not in keys:
            why = ("이 run 은 5-1 이 들어가기 전(2026-11-21)의 동작 트랙 run 이다 — 단계 목록에 5-1 이 없다. "
                   if track.get("motion_legacy") and a.from_stage == "5-1" else "")
            print(f"[오류] --from {a.from_stage} — 이 트랙의 단계가 아니다. {why}단계: {' · '.join(keys)}")
            return EXIT_FAIL
        redo_keys = keys[keys.index(a.from_stage):]
        run.redo = set(redo_keys)
    bad = unused_args(a, track, keys, run)
    if bad:
        msg, hint = bad
        print(f"[오류] {msg}")
        if hint:
            print(f"  다시 돌리려면:\n    {hint}")
        return EXIT_FAIL
    if a.from_stage:
        rig_redo = [k for k in redo_keys if k in RIG_STAGES]
        if track.get("track") != "motion" and rig_redo:
            users = adopted_by(a.name)
            if users:
                print(f"[오류] --from {a.from_stage} 은 리그 06_rig/{a.name} 를 다시 만든다({', '.join(rig_redo)}) — "
                      "이 리그는 채택돼 있다:")
                for ch, f in users:
                    print(f"    {ch}  ({f})")
                print("  그 리그에 구운 동작 클립이 모두 낡게 된다. 다른 이름(--name)의 새 run 으로 리그를 만들어 비교한 뒤 바꾼다.")
                return EXIT_FAIL
        ok, why = from_precheck(STAGE_BY_KEY[a.from_stage])
        if not ok:
            print(f"\n[정지] --from {a.from_stage}: {why}")
            print("  아무것도 옮기지 않았다(마커 · 산출물 · run 기록 그대로). 이 단계를 돌 수 있는 기계에서 같은 명령을 준다:")
            print(f"    {resume_hint(a, track, '--from ' + a.from_stage)}")
            return EXIT_HUMAN

    if created:
        # 이어받을 때 트랙을 가르는 기록 (2026-11-29~). dry-run 은 쓰지 않는다(write_meta 가 거른다)
        run.write_meta({"track": track.get("track", "appearance")}
                       | ({"character": track["character"]} if track.get("track") == "motion" else {}))
    if track.get("track") == "motion":
        if not track["motion_legacy"] and not run.meta().get("motion_51"):
            run.write_meta({"motion_51": True})
        print(f"트랙: 동작 — 캐릭터 {track['character']} (리그 {track['rig_dir']}), 납품 이름 {track['clip_key']}")
        if track["motion_legacy"]:
            print("5-1: 이 run 은 동작 트랙에 5-1 이 들어가기 전(2026-11-21) 것이다 — 건너뛴다 "
                  "(BAKE 는 05_smpl_mesh/<클립>/smpl_tpose.obj, 없으면 bake.fallback_height)")
    elif track.get("seam_passes"):
        print(f"5-4b: {track['config_path']} — " + " → ".join(p["label"] for p in track["seam_passes"]))
        run.write_meta({"seam_smooth_5_4b": {"applied": True, "config": str(track["config_path"]),
                                             "passes": [p["label"] for p in track["seam_passes"]]}})
    else:
        print(f"5-4b 설정 없음 — 건너뜀 ({track['seam_skip']})")
        run.write_meta({"seam_smooth_5_4b": {"applied": False, "reason": track["seam_skip"]}})

    if a.from_stage:
        apply_from(run, a, dict(track, name=a.name), redo_keys, a.dry_run)

    # --- 어디서부터? ---
    # track 에는 name 이 없다 — 동작 트랙의 stage_outputs(BAKE · G4) 가 motion_dir(c) 로 c["name"] 을 읽는다
    # (2026-11-23 BAKE 완료 run 의 --resume 이 KeyError: 'name' 으로 죽었다)
    start, skipped, problem = resume_point(run, a.name, a.section, stages, dict(track, name=a.name))
    if skipped:
        print(f"건너뜀 (완료됨): {', '.join(skipped)}")
    if problem:
        print(f"\n[정지] {problem['stage']}: {problem['reason']}")
        for m in problem["missing"]:
            print(f"  없음: {m}")
        print("\n  Pod 에서 회수하지 않았거나 산출물이 지워졌다.")
        print(f"  회수했다면 다시 --resume, 그 단계부터 다시 돌리려면 (마커 · 남은 산출물은 지우지 않고 보존):")
        print(f"    {resume_hint(a, track, '--from ' + problem['stage'])}")
        return EXIT_HUMAN
    if start is None:
        print("\n모든 단계 완료. Unity 반입은 수동이다 (RUNBOOK 6절).")
        return EXIT_OK

    # --- 구간 확인 ---
    # 실행 환경을 추정하지 않는다. 다음 단계가 이 기계에서 돌 수 없으면 멈추고 알린다.
    print(f"\n다음 단계: [{start['key']}] {start['desc']}  (구간 {start['section']})")
    remaining = [s for s in stages if not run.is_done(s["key"])]
    sections = list(dict.fromkeys(s["section"] for s in remaining))  # 파이프라인 순서 유지
    if len(sections) > 1:
        print(f"남은 구간: {' → '.join(sections)} — 구간이 바뀌는 지점에서 회수가 필요하다")

    # --- 실행 ---
    print("\n" + "=" * 62)
    ctx = dict(name=a.name, video=a.video or run.meta().get("video"),
               user_point=a.point, keyframe=a.keyframe, seed=0,
               force_keyframe=a.force_keyframe, **track)
    ctx.update({k: v for k, v in run.meta().items()
                if k in ("frames", "width", "height", "frame", "keyframe")})
    if a.keyframe:
        # 사람이 고른 키프레임이 run 기록보다 우선한다. 프레임 번호는 파일명에서 읽는다
        # — 5-1·5-5 가 같은 프레임의 SMPL 메쉬를 써야 하므로 추측하지 않는다.
        frame = frame_from_name(a.keyframe)
        if frame is None:
            print(f"[오류] --keyframe 파일명에서 프레임 번호를 읽지 못했다: {a.keyframe}")
            print("  key<순위>_f<프레임번호>.png 꼴이어야 한다 (예: key2_f00006.png)")
            return EXIT_FAIL
        ctx["keyframe"], ctx["frame"] = a.keyframe, frame
        ctx["keyframe_by_user"] = True

    here = a.section or remaining[0]["section"]
    if here == MAC and remaining[0]["section"] == MAC:
        # mac 구간에서 시작한다 (--resume) — 첫 단계 전에 이 기계가 Blender 구간을 돌 수 있는지 본다
        ok, why = blender_section_ready()
        print(f"\nBlender 구간 판정: {'가능' if ok else '불가'} — {why}")
        if not ok:
            return blender_unavailable(remaining[0], ctx, run, a, why)
    for s in remaining:
        if s["section"] != here:
            # 구간 경계. 이 기계가 다음 구간을 돌 수 있으면 이어서 돌고, 아니면 끊고 인계한다.
            # 판정은 pod → mac 경계에서만 한다 (GPU 단계는 run_stage 의 환경 검사가 맡는다).
            if here == POD and s["section"] == MAC and not a.section:
                ok, why = blender_section_ready()
                if not ok:
                    return handoff(here, s, ctx, run, a, why)     # 사유는 "멈춘 사유" 로 출력된다
                print("=" * 62)
                print(f"\nBlender 구간 판정: 가능 — {why}")
                print(f"[계속] {here} 구간 완료. 이 기계에서 [{s['key']}] 부터 {s['section']} 구간을 이어 돈다.")
                here = s["section"]
            else:
                return handoff(here, s, ctx, run, a,
                               f"--section {a.section} 로 구간을 지정했다" if a.section else None)
        code = run_stage(s, ctx, run, a.dry_run)
        if code != EXIT_OK:
            return code
        # 기록을 --until 정지보다 먼저 한다. 순서가 반대였을 때는 --until 로 멈춘 run 을
        # 이어받으면 키프레임·프레임 번호가 남아 있지 않았다 (2026-10-08 시험에서 발견).
        run.write_meta({k: ctx[k] for k in ("frames", "width", "height", "frame", "keyframe")
                        if ctx.get(k) is not None})
        if a.until and s["key"] == a.until:
            print("=" * 62)
            print(f"\n[정지] --until {a.until} 에 도달했다. 이어서 돌리려면 --resume.")
            return EXIT_OK

    print("=" * 62)
    print("\n모든 단계 완료. Unity 반입은 수동이다 (RUNBOOK 6절):")
    print("  Rig → Animation Type: Generic  (Humanoid 로 두면 동작이 왜곡된다)")
    print("  Material → URP Base Map 에 textures/<샘플>_tex_0.png 연결")
    return EXIT_OK


def resume_cmd(a, c):
    return (f"python scripts/orchestrate.py "
            + (f"--motion --character {c['character']} " if c.get("track") == "motion" else "")
            + f"--name {a.name} --resume")


def retrieve_list(a, c, run: Run):
    """Pod → 맥 회수 목록. 04_wham 만 폴더 이름이 다르다 — WHAM 이 입력 클립 이름(<샘플>_masked)으로 쓴다."""
    if c.get("track") == "motion":
        subs = (("02_sam2", a.name), ("04_wham", f"{a.name}_masked"))
        if not c.get("motion_legacy"):
            subs += (("05_smpl_mesh", a.name),)
    else:
        subs = (("02_sam2", a.name), ("03_trellis2", a.name),
                ("04_wham", f"{a.name}_masked"), ("05_smpl_mesh", a.name))
    return [run.root] + [data(d, sub) for d, sub in subs]


def handoff(here, s, c, run: Run, a, why):
    """구간 경계에서 멈추고 인계한다. why 는 멈춘 사유 (None 이면 사유 없이 예전 문구)."""
    print("=" * 62)
    print(f"\n[인계] {here} 구간 완료. 다음 [{s['key']}] 은 {s['section']} 구간이다."
          + (f"\n  멈춘 사유: {why}" if why else ""))
    if here == POD and a.section:
        print("\n  이 기계에서 이어가려면: --section 없이 이어받는다 (Blender 구간 판정을 거쳐 이어 돈다)")
        print(f"    {resume_cmd(a, c)}")
    elif here == POD:
        print("\n  이 기계에서 이어가려면: Blender 4.5 LTS 를 설치하고(필요하면 numpy · joblib 도) "
              "BLENDER=<경로> 로 지정한 뒤")
        print(f"    BLENDER=<경로> {resume_cmd(a, c)}")
    if here == POD:
        print("\n  다른 기계(맥북)에서 이어가려면: 아래를 회수한 뒤 이어받는다:")
        for p in retrieve_list(a, c, run):
            print(f"    {p}")
        print(f"\n    {resume_cmd(a, c)}")
    else:
        # 2026-11-26 — 동작 트랙인데 --motion --character 없이 출력하던 줄
        print(f"\n    {resume_cmd(a, c)}")
    if why and not a.section:
        run.add_attempt({"stage": s["key"], "verdict": "HUMAN(Blender 구간 실행 불가)", "reason": why})
    return EXIT_HUMAN


def blender_unavailable(s, c, run: Run, a, why):
    """mac 구간에서 시작했는데 Blender 구간을 돌 수 없다 — traceback 대신 안내하고 멈춘다."""
    print("=" * 62)
    print(f"\n[정지] 다음 [{s['key']}] 은 Blender 구간인데 이 기계에서 실행할 수 없다 — {why}")
    print("  Blender 4.5 LTS 를 설치하고(필요하면 numpy · joblib 도) BLENDER=<경로> 로 지정한 뒤 이어받는다:")
    print(f"    BLENDER=<경로> {resume_cmd(a, c)}")
    run.add_attempt({"stage": s["key"], "verdict": "HUMAN(Blender 구간 실행 불가)", "reason": why})
    return EXIT_HUMAN


def run_stage(s, c, run: Run, dry) -> int:
    """단계 하나를 게이트·재시도까지 처리한다. 종료 코드를 돌려준다."""
    key = s["key"]
    print(f"\n[{key}] {s['desc']}")

    # ---- 환경이 이 기계에 있는가 (이미지 Pod 는 이미지 하나에 환경 하나) ----
    envs = ENV_ROOT / "micromamba" / "envs"
    if s["env"] and not dry and envs.is_dir() and not (envs / s["env"]).exists():
        print(f"\n[정지] {key} 는 {s['env']} 환경에서 돈다 — 이 기계({envs})에 없다")
        print(f"  {s['env']} 환경이 있는 Pod(이미지 Pod 라면 {s['env']} 이미지)에서 이어받는다:")
        print(f"    python scripts/orchestrate.py --name {c['name']} --resume"
              + (f" --motion --character {c['character']}" if c.get("track") == "motion" else ""))
        run.add_attempt({"stage": key, "verdict": "HUMAN(환경 없음)", "env": s["env"], "env_root": str(ENV_ROOT)})
        return EXIT_HUMAN

    # ---- G0: 자체 게이트. FAIL 이면 즉시 종료 (설계 3절) ----
    if key == "G0":
        m, bad = probe_input(c["video"], dry)
        if m is None:
            print(f"    실패: {bad}")
            return EXIT_FAIL
        if not dry:
            print(f"    실측 {m['frames']}프레임 {m['fps']}fps {m['width']}x{m['height']}")
            c.update(m)
        if bad:
            print("\n[종료] G0 불합격 — 입력이 조건을 만족하지 않는다")
            for b in bad:
                print(f"  - {b}")
            print("\n  영상 재소싱·재생성은 파이프라인 밖의 일이다. 조건은 RUNBOOK 0절.")
            run.add_attempt({"stage": "G0", "verdict": "FAIL", "reasons": bad, "metrics": m})
            return EXIT_FAIL
        run.add_attempt({"stage": "G0", "verdict": "PASS", "metrics": m})
        run.mark_done(key, [], 0)
        return EXIT_OK

    # ---- G1a: 사람이 키프레임을 지정했으면 재선정하지 않는다 ----
    if key == "G1a" and c.get("keyframe_by_user"):
        print(f"    건너뜀: --keyframe 지정 ({Path(c['keyframe']).name}, frame={c['frame']})")
        run.add_attempt({"stage": key, "verdict": "SKIP(--keyframe)",
                         "params": {"keyframe": str(c["keyframe"])}})
        run.mark_done(key, [], 0)
        return EXIT_OK

    # ---- S3 앞: 키프레임 결정 ----
    if key == "S3" and not c.get("keyframe"):
        kf, frame = pick_keyframe(c["name"], dry)
        if kf is None and not dry:
            print("    실패: 키프레임 후보를 찾지 못했다")
            return EXIT_FAIL
        c["keyframe"], c["frame"] = kf, frame
        print(f"    키프레임: {Path(kf).name if kf else '(dry)'}  frame={frame}")

    max_tries = {"S2": S2_MAX_TRIES, "S3": G2_MAX_TRIES}.get(key, 1)
    base = prior_tries(run, key)
    for n in range(1, max_tries + 1):
        # 로그 · 판정 JSON 의 이름표. 이어받기(--resume)로 같은 단계를 다시 돌리면 번호를
        # 이어 붙인다 — 2026-10-12 에 dog 의 G2r FAIL 판정(gate_g2r_try1.json)이 다음 날
        # 재판정 PASS 로 덮여 사라졌다. 실패 판정은 게이트의 시험지다 (9/10 교훈).
        tag = f"try{base + n}"
        note = ""
        # 재시도 파라미터 (설계 3절)
        if key == "S2":
            c["s2_prompt"], how = s2_prompt(n, c)
            c["point"] = c.get("user_point") if c["s2_prompt"] == "point" else None
            note = f"prompt={c['s2_prompt']} ({how})"
        elif key == "S3" and n > 1:
            c["seed"] = n - 1
            note = f"seed={c['seed']}"
            # 덮어쓰기 금지 — 이전 산출물을 _probe 로 보존한다
            saved = preserve_probe(data("03_trellis2", c["name"]), n - 1, dry)
            c["preserved"] = saved
        if note:
            print(f"    시도 {n}/{max_tries}: {note}")

        if not dry:
            for o in stage_outputs(key, c["name"], c):
                Path(o).parent.mkdir(parents=True, exist_ok=True)
        pre = pre_command(key, c)
        if pre:
            prc = run_cmd(build_cmd(s["env"], pre), run.logs / f"{key}_pre.log", dry)
            if prc != 0 and not dry:
                print(f"    실패: 선행 명령이 종료 코드 {prc} — {run.logs / f'{key}_pre.log'}")
                run.add_attempt({"stage": key, "n": n, "verdict": "PRE_ERROR", "rc": prc})
                return EXIT_FAIL
        if key in ("5-4b", "CLIPFBX") and not dry:
            # 다시 돌 때 앞 산출물을 덮지 않는다 — 옮겨 둔다 (납품 FBX · 스무딩 리그 보존)
            for o in stage_outputs(key, c["name"], c):
                if Path(o).exists():
                    keep = Path(o).with_name(f"{Path(o).name}.prev_{datetime.now():%Y%m%d_%H%M%S}")
                    Path(o).rename(keep)
                    print(f"    기존 산출물 보존 → {keep.name}")
        cmd = build_cmd(s["env"], stage_command(key, c))
        t0 = datetime.now()
        rc = run_cmd(cmd, run.logs / f"{key}_{tag}.log", dry)
        elapsed = (datetime.now() - t0).total_seconds()
        if key == "G1a" and rc == EXIT_HUMAN and not dry:
            # 재선정이 사람에게 넘겼다 — 실패가 아니라 정지다. 사유는 로그에 있다.
            log = run.logs / f"{key}_{tag}.log"
            run.add_attempt({"stage": key, "n": n, "verdict": "HUMAN",
                             "elapsed_s": round(elapsed, 1)})
            print("\n[정지] G1a — 이 클립에는 다리가 벌어진 프레임이 없는데 동작은 다리를 움직인다")
            for line in log.read_text(errors="replace").splitlines():
                if line.startswith("[인계]"):
                    print(f"  {line}")
            print("\n  다리가 붙은 채 만든 메쉬는 리깅에서 좌우가 갈리지 않는다 (char_shuffle f60).")
            print("  권고: 다리가 벌어진 프레임이 있는 영상으로 다시 만든다.")
            print(f"  강행: python orchestrate.py --name {c['name']} --resume --force-keyframe")
            print(f"  직접 지정: python orchestrate.py --name {c['name']} --resume "
                  f"--keyframe <후보.png>")
            print(f"  후보: {data('02_sam2', c['name'], 'keyframes')}   로그: {log}")
            return EXIT_HUMAN
        if rc != 0 and not dry:
            print(f"    실패: 단계가 종료 코드 {rc} 로 끝났다 — {run.logs / f'{key}_{tag}.log'}")
            run.add_attempt({"stage": key, "n": n, "verdict": "ERROR", "rc": rc,
                             "elapsed_s": round(elapsed, 1)})
            return EXIT_FAIL

        # 산출물 확인. Blender 는 --python 스크립트가 예외로 죽어도 종료 코드 0 을
        # 내므로 rc 만으로는 실패를 잡지 못한다 (2026-09-30 시험 c 에서 5-5·FBX 가
        # 그렇게 "통과" 했다). 선언한 산출물이 실제로 생겼는지가 완료 판정이다.
        if not dry:
            miss = [o for o in stage_outputs(key, c["name"], c) if not has_output(o)]
            if miss:
                print(f"    실패: 단계는 끝났는데 산출물이 없다 (종료 코드 {rc})")
                for m in miss:
                    print(f"      없음: {m}")
                print(f"      로그: {run.logs / f'{key}_{tag}.log'}")
                run.add_attempt({"stage": key, "n": n, "verdict": "NO_OUTPUT", "rc": rc,
                                 "missing": [str(m) for m in miss],
                                 "elapsed_s": round(elapsed, 1)})
                return EXIT_FAIL

        # ---- G4: 단계 자신이 판정이다. CHECK/FAIL 은 완료로 두지 않고 사람에게 넘긴다 ----
        if key == "G4":
            return g4_verdict(c, run, tag, elapsed, dry)

        # ---- 게이트 ----
        gc = gate_command(key, c, run, tag)
        if gc is None:
            run.add_attempt({"stage": key, "n": n, "verdict": "OK(게이트 없음)",
                             "params": gate_params(key, c), "elapsed_s": round(elapsed, 1)})
            run.mark_done(key, stage_outputs(key, c["name"], c), elapsed)
            return EXIT_OK

        grc = run_cmd(build_cmd(s["env"], gc), run.logs / f"{key}_{tag}_gate.log", dry)
        gj = run.gates / f"gate_{gc[1].split('gate_')[1].split('.py')[0]}.json"
        if not dry and grc not in (0, 1):
            # 게이트 규약은 PASS 0 / FAIL 1 이다. 그 밖은 게이트가 깨진 것이다.
            print(f"    [오류] 게이트가 종료 코드 {grc} 로 죽었다 — 판정이 아니다")
            print(f"    로그: {run.logs / f'{key}_{tag}_gate.log'}")
            run.add_attempt({"stage": key, "n": n, "verdict": "GATE_ERROR", "rc": grc,
                             "params": gate_params(key, c)})
            return EXIT_FAIL
        # 게이트는 고정 파일명으로 쓴다. 재시도가 덮어쓰지 않게 시도별로 보존한다.
        kept = gj.with_name(f"{gj.stem}_{tag}.json")
        if gj.exists() and not dry:
            gj.replace(kept)
            gj = kept
        verdict, reasons = read_verdict(gj, dry, grc)
        print(f"    게이트: {verdict}" + (f" — {'; '.join(reasons)}" if reasons else ""))
        run.add_attempt({"stage": key, "n": n, "verdict": verdict, "reasons": reasons,
                         "params": gate_params(key, c), "gate_json": str(gj),
                         "preserved": c.pop("preserved", None),
                         "elapsed_s": round(elapsed, 1),
                         "at": datetime.now().isoformat(timespec="seconds")})
        if verdict == "PASS" or dry:
            if key == "S5":
                # G3 는 S5 의 두 번째 판정이다 — S5 마커보다 먼저 돈다. 그래서 이미 S5 를 마친 run 은 --resume 해도
                # G3 를 다시 돌리지 않는다(S5 가 건너뜀). G3 판정 JSON 은 S5 의 필수 산출물이 아니다(예전 run 에는 없다).
                g = g3_review(s, c, run, tag, dry)
                if g != EXIT_OK:
                    return g
            run.mark_done(key, stage_outputs(key, c["name"], c), elapsed)
            return EXIT_OK

        # ---- G2r: 재시도하지 않는다 (이상 탐지 지표) ----
        if key == "5-4":
            print("\n[정지] G2r 불합격 — 자동 재시도 대상이 아니다")
            for r in reasons:
                print(f"  - {r}")
            print("\n  G2r 의 불합격 사유는 이상 탐지 신호다 (9/22 재정의). 같은 입력을 다시 돌려도")
            print("  같은 값이 나온다. 상류를 봐야 한다 — 메쉬 잘림, 부유 지오메트리로 인한")
            print("  높이 부풀음, WHAM 체형 추정 이상.")
            print(f"  판정: {gj}")
            return EXIT_HUMAN

    # ---- 상한 도달 → 사람 개입 ----
    return exhausted(key, c, run)


G3_REGRESSOR = ("repos", "WHAM", "dataset", "body_models", "J_regressor_coco.npy")


def g3_command(c, run: "Run"):
    """S5 뒤 G3(재투영 일관성) → argv. 회귀 행렬은 환경 루트의 WHAM 에서 (SMPL 본체가 아니라 이미지에도 들어 있다)."""
    n = c["name"]
    if not (c.get("width") and c.get("height")):
        raise SystemExit("[오류] G3 에 G0 영상 크기가 없다 (run.json 의 width · height)")
    return ["python", str(scripts_dir() / "gate_g3.py"),
            "--pkl", str(wham_pkl(n)),
            "--tracking", str(data("04_wham", f"{n}_masked", "tracking_results.pth")),
            "--regressor", str(ENV_ROOT.joinpath(*G3_REGRESSOR)),
            "--width", str(c["width"]), "--height", str(c["height"]),
            "--out", str(run.gates), "--name", f"{n}_g3"]


def g3_review(s, c, run: "Run", tag, dry):
    """G3 — PASS / CHECK 를 기록하고 안내한다. CHECK 여도 실행은 멈추지 않는다(EXIT_OK).
    G3 가 돌지 못하면(입력 · 회귀 행렬 없음 등) 판정 없이 지나가지 않고 멈춘다 — 게이트 오류와 같다."""
    print("    G3 재투영 일관성:")
    if dry and not (c.get("width") and c.get("height")):
        # dry-run 은 G0 를 실측하지 않는다 — 실제 실행에서는 G0 가 잰 크기로 돈다(없으면 g3_command 가 멈춘다)
        print("    G3: (dry — run.json 에 G0 영상 크기가 없어 명령을 조립하지 않았다)")
        return EXIT_OK
    log = run.logs / f"G3_{tag}.log"
    rc = run_cmd(build_cmd(s["env"], g3_command(c, run)), log, dry)
    if dry:
        print("    G3: (dry)")
        return EXIT_OK
    gj = run.gates / "gate_g3.json"
    if rc != 0 or not gj.exists():
        print(f"    [오류] G3 가 판정을 내지 못했다 (종료 코드 {rc}) — 로그: {log}")
        run.add_attempt({"stage": "G3", "verdict": "ERROR", "rc": rc, "log": str(log)})
        return EXIT_FAIL
    kept = gj.with_name(f"gate_g3_{tag}.json")
    gj.replace(kept)
    d = json.loads(kept.read_text())
    m = d.get("metrics", {})
    spans = m.get("check_spans", [])
    b = m.get("body", {})
    print(f"    G3: {d['verdict']}  (몸 관절 오차 중앙 {b.get('median')} · p95 {b.get('p95')}, "
          f"키 대비 {d['thresholds']['frame_max']} 초과 최장 {m.get('longest_run')}프레임 연속)")
    run.add_attempt({"stage": "G3", "verdict": d["verdict"], "reasons": d.get("reasons", []),
                     "check_spans": spans, "gate_json": str(kept),
                     "at": datetime.now().isoformat(timespec="seconds")})
    run.write_meta({"g3": {"verdict": d["verdict"], "check_spans": spans, "gate_json": str(kept)}})
    if d["verdict"] == "CHECK":
        print("    ⚠️  CHECK — 불합격이 아니다, 실행은 계속한다. WHAM 이 약한 자세 구간(눕기 · 엎드리기 · 기기)으로 보인다:")
        for sp in spans:
            print(f"       f{sp['start']}~f{sp['end']} ({sp['frames']}프레임, 최대 {100 * sp['max']:.1f}%)")
        if c.get("track") == "motion":
            print(f"       할 일 ① 역할표 {c.get('roles_path')} 의 '{c.get('clip_key')}' bake.ground_align 확인"
                  f" (지금: {_ground_align_now(c)}) — 결과물의 바닥은 G4 가 판정한다")
        print(f"       할 일 {'②' if c.get('track') == 'motion' else '①'} 겹침 영상으로 그 구간을 본다 (wham 환경):")
        print(f"         python scripts/overlay_vis.py --pkl {wham_pkl(c['name'])} --video {c.get('video')} "
              f"--smpl-model {ENV_ROOT.joinpath('repos', 'WHAM', 'dataset', 'body_models', 'smpl', 'SMPL_NEUTRAL.pkl')}")
        print(f"       판정: {kept}")
    return EXIT_OK


def _ground_align_now(c):
    """동작 클립의 역할표 bake.ground_align 현재 값 (안내용 — 읽지 못하면 사유)."""
    try:
        clips = json.loads(Path(c["roles_path"]).read_text()).get("clips", {})
        return (clips.get(c["clip_key"], {}).get("bake") or {}).get("ground_align", "없음")
    except (OSError, KeyError, ValueError) as e:
        return f"읽지 못함 ({type(e).__name__})"


def g4_verdict(c, run: "Run", tag, elapsed, dry):
    """G4 판정 읽기. PASS · ACCEPTED · EXEMPT · N/A → 완료. CHECK · FAIL → 완료로 두지 않고 종료 코드 2.

    판정 JSON 은 시도마다 run/gates/ 에 복사해 둔다 — 수용 뒤 재판정이 앞 판정을 덮지 않게 (9/10 교훈).
    수용 기록은 여기서 쓰지 않는다. 사람이 accept_clip.py 로 남긴다.
    """
    gj = stage_outputs("G4", c["name"], c)[0]
    if dry:
        print("    G4: (dry)")
        run.mark_done("G4", [], 0)
        return EXIT_OK
    d = json.loads(gj.read_text())
    kept = run.gates / f"g4_{c['name']}_{tag}.json"
    kept.write_text(gj.read_text())
    v = d.get("verdict", "?")
    parts = {p: (d.get(p) or {}).get("verdict") for p in ("edges", "sweep", "ground")}
    reasons = [r for p in ("edges", "sweep", "ground") for r in (d.get(p) or {}).get("reasons", [])]
    print(f"    G4: {v}  (늘어남 {parts['edges']} · 발 쓸기 {parts['sweep']} · 바닥 {parts['ground']})")
    for r in reasons:
        print(f"      - {r}")
    run.add_attempt({"stage": "G4", "verdict": v, "parts": parts, "reasons": reasons,
                     "gate_json": str(kept), "elapsed_s": round(elapsed, 1),
                     "at": datetime.now().isoformat(timespec="seconds")})
    if v in G4_OK:
        run.mark_done("G4", [gj], elapsed)
        return EXIT_OK
    bad = [p for p, pv in parts.items() if pv in ("CHECK", "FAIL")]
    print(f"\n[정지] G4 {v} — 클립 FBX 를 내보내지 않는다. 사람이 본다.")
    print(f"  판정: {kept}")
    print(f"  애니메이션: {motion_dir(c) / 'animated.blend'}")
    print("  받아들이면 수용 기록을 남기고 이어받는다 (G4 만 다시 판정한다):")
    for p in bad:
        print(f"    python3 tools/review/accept_clip.py --roles {c['roles_path']} --clip {c['name']} "
              f"--gate {p} --g4 {gj} --reason \"<사유>\"")
    print(f"    python scripts/orchestrate.py --motion --character {c['character']} --name {c['name']} --resume")
    print("  역할표(bake.ground_align 등) · 리그를 고쳐 다시 굽는다면 (이전 판 · 판정은 _from<일시> 로 보존):")
    print(f"    python scripts/orchestrate.py --motion --character {c['character']} --name {c['name']} --resume --from BAKE")
    return EXIT_HUMAN


def prior_tries(run: "Run", key):
    """이 run 에서 이 단계가 이미 몇 번 시도됐는가 — 남아 있는 로그의 가장 큰 번호."""
    nums = [int(m.group(1)) for f in run.logs.glob(f"{key}_try*.log")
            if (m := re.fullmatch(rf"{re.escape(key)}_try(\d+)\.log", f.name))]
    return max(nums, default=0)


def gate_params(key, c):
    if key == "S2":
        return {"prompt": c.get("s2_prompt"), "point": c.get("point")}
    if key == "S3":
        return {"seed": c.get("seed"), "keyframe": str(c.get("keyframe"))}
    return {}


def read_verdict(gate_json: Path, dry, rc):
    """게이트 판정. JSON 을 우선 읽고, 없으면 종료 코드로 판단한다.

    종료 코드만으로도 분기는 되지만(PASS 0 / FAIL 1), 사유를 남기려면 JSON 이 필요하다.
    """
    if dry:
        return "PASS(dry)", []
    if gate_json.exists():
        d = json.loads(gate_json.read_text())
        return d.get("verdict", "?"), d.get("reasons", [])
    return ("PASS" if rc == 0 else "FAIL"), [f"판정 JSON 없음 (종료 코드 {rc})"]


def exhausted(key, c, run: Run):
    """자동 재시도를 다 썼다. 실패가 아니라 정지다 (설계 4절)."""
    hist = json.loads((run.root / "attempts.json").read_text())
    mine = [h for h in hist if h.get("stage") == key]
    print(f"\n[정지] {key} 게이트를 통과하지 못했다 ({len(mine)}회 시도)")
    for h in mine:
        print(f"  시도 {h.get('n')}  {h.get('params')}  {h.get('verdict')}"
              + (f"  {'; '.join(h.get('reasons', []))}" if h.get("reasons") else ""))
    if key == "S2":
        # 좌표를 눈으로 읽을 수 있게 격자 이미지를 만들어 둔다. 사람 개입 지점의
        # 실전 보완이다 — 좌표를 물어보면서 그림을 주지 않으면 답할 수가 없다.
        grid = data("02_sam2", c["name"], "_grid.png")
        rc = run_cmd(build_cmd("sam2", ["python", str(scripts_dir() / "frame_grid.py"),
                                        "--video", str(c["video"]), "--out", str(grid)]),
                     run.logs / "frame_grid.log", False)
        print(f"\n  좌표 격자: {grid}" if rc == 0 else
              f"\n  (격자 생성 실패 — {run.logs / 'frame_grid.log'})")
        print(f"  이 그림에서 대상 몸통의 픽셀 좌표를 읽어:")
        print(f"    python scripts/orchestrate.py {_motion_args(c)}--name {c['name']} --resume --point <x>,<y>")
        print("  여러 점은 ';' 로 잇는다: --point 540,250;380,520;540,1190")
        print("  자동 프롬프트(실루엣 6점 → 10점 → 상자)가 모두 불합격한 경우다 — 옷의 겹마다")
        print("  한 점씩(머리 · 겉옷 · 속살 · 바지) 찍어 준다.")
    elif key == "S5":
        print("\n  WHAM 이 클립 전체를 한 사람으로 추적하지 못했다. 다시 돌려도 같은 결과다.")
        print("  먼저 마스크를 본다 — 몸의 일부만 잡힌 마스크에서 이렇게 된다 (listener 사례):")
        print(f"    {data('02_sam2', c['name'], c['name'] + '_masked.mp4')}")
        print("  마스크가 틀렸으면 S2 부터 다시 (S2 이후 마커 · 산출물은 지우지 않고 보존한다):")
        print(f"    python scripts/orchestrate.py {_motion_args(c)}--name {c['name']} --resume --from S2 --point <x>,<y>[;<x>,<y>...]")
    elif key == "S3":
        print(f"\n  seed 를 바꿔도 같은 실패가 반복됐다. 모델이 이 입력에서 일관되게")
        print("  실패하는 것이라 다른 키프레임을 시도하는 편이 낫다:")
        print(f"    python orchestrate.py --name {c['name']} --resume --keyframe <다른 후보.png>")
        print(f"  후보 목록: {data('02_sam2', c['name'], 'keyframes', 'candidates.json')}")
    print(f"\n  시도 이력: {run.root / 'attempts.json'}")
    return EXIT_HUMAN


def _motion_args(c):
    return f"--motion --character {c['character']} " if c.get("track") == "motion" else ""


def frame_from_name(path):
    """key2_f00006.png → "6". 못 읽으면 None."""
    stem = Path(path).stem
    if "_f" not in stem:
        return None
    tail = stem.rsplit("_f", 1)[1]
    return str(int(tail)) if tail.isdigit() else None


def pick_keyframe(name, dry):
    """candidates.json 의 1위를 고른다.

    선정은 G1a 단계(select_keyframes.py)가 끝냈고 여기서는 그 결과를 읽기만 한다.
    사람이 바꾸려면 --keyframe 으로 덮어쓴다.

    **파일 목록이 아니라 candidates.json 을 읽는다.** 2026-10-08 까지는
    `key1_f*.png` 를 이름순으로 나열해 첫 장을 집었는데, S2 재시도마다 key1 이
    쌓여 있어(char_shuffle 에 4장) 1위가 아닌 것을 집을 수 있었다. 9/30 E2E 에서
    그것이 실제 1위(f60)와 같았던 것은 우연이다.
    """
    kd = data("02_sam2", name, "keyframes")
    if dry:
        return str(kd / "key1_fXXXXX.png"), "XXXXX"
    cj = kd / "candidates.json"
    if not cj.exists():
        return None, None
    top = json.loads(cj.read_text()).get("topk") or []
    if not top:
        return None, None
    frame = int(top[0]["frame"])
    kf = kd / f"key1_f{frame:05d}.png"
    if not kf.exists():
        return None, None
    return str(kf), str(frame)


if __name__ == "__main__":
    sys.exit(main())
