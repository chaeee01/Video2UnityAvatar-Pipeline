"""에이전트가 보는 세계 — 실제 run 폴더(LiveWorld) 또는 평가 세트 사례(OfflineWorld).

조회는 읽기만 한다. 계획 · 실행의 명령은 여기의 명령 틀(steps)로만 만든다 — 모델의 문자열은 argv 에 들어가지 않는다
(인자는 닫힌 값 gate · role 뿐, 사유 문장은 코드가 정한 문구). 실행은 셸 없이 argv 목록으로.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .. import rules
from ..situation import _rel_in_run, build_given
from ..view import view as make_view

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))                     # character_config — 오케스트레이터와 같은 클립 해석

NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
HIDE_GATE_KEYS = ("blend", "anim", "label_blend")
OFFLINE_NOTE = "오프라인 평가 — 보여 줄 칸(view)과 규칙(rules_check)만 제공한다"


class WorldError(Exception):
    pass


def _rule_answer(given):
    out = rules.apply(given) if given else None
    if out is None:
        return {"rule": None, "answer": "해당 없음 — 규칙 층이 답하지 않는다"}
    rid = next((b[5:] for b in out["basis"] if b.startswith("rule:")), None)
    return {"rule": rid, "action": out["action"], "reason": out["reason"]}


class LiveWorld:
    offline = False

    def __init__(self, run_dir, data_root, repo, character=None, handoff=None, runner=None,
                 real_data=None, exec_python=None):
        self.data = Path(data_root).resolve()
        self.run_dir = Path(run_dir).resolve()
        self.repo = Path(repo).resolve()
        self.real_data = Path(real_data or (Path.home() / "data")).resolve()
        if self.data.name != "data":
            raise WorldError(f"데이터 뿌리는 <볼륨>/data 여야 한다: {self.data}")
        if self.run_dir.parent != self.data / "runs":
            raise WorldError(f"run 폴더가 {self.data / 'runs'} 아래가 아니다: {self.run_dir}")
        self.vol = self.data.parent
        self.meta = json.loads((self.run_dir / "run.json").read_text())
        self.hist = json.loads((self.run_dir / "attempts.json").read_text())
        self.character = self.meta.get("character") or character
        self.name = self.meta.get("name") or ""
        givens = build_given(self.run_dir, self.data, self.character)
        self.handoffs = [g["handoff"] for g in givens]
        pick = [g for g in givens if handoff in (None, g["handoff"])]
        self.given = pick[0] if pick else None
        self.runner = runner or self._subprocess
        # 실행 단계(역할표 도구 · orchestrate.py)의 인터프리터 — 명령줄(사람)에서만 정한다. 모델의 어떤 인자로도 바뀌지 않는다.
        # 에이전트는 SDK 가 있는 가상 환경에서, 실행은 Blender 구간 모듈(numpy · joblib)이 있는 인터프리터에서 돈다(docs/HANDOFF_AGENT.md 3절).
        if exec_python is not None:
            p = Path(exec_python)
            if not (p.is_absolute() and p.is_file() and os.access(p, os.X_OK)):
                raise WorldError(f"--exec-python 은 절대 경로의 실행 파일이어야 한다: {exec_python}")
        self.python = str(exec_python) if exec_python else sys.executable
        self.exec_python = {"path": self.python, "source": "명령줄 --exec-python" if exec_python else "에이전트 인터프리터(기본)"}
        self.roots = {"data": [self.data, Path(data_root)], "repo": [self.repo, Path(repo)]}

    # ------------------------------------------------------------ 조회
    def run_status(self):
        done = sorted(p.name[:-5] for p in (self.run_dir / "done").glob("*.done")) if (self.run_dir / "done").is_dir() else []
        last = self.hist[-1] if self.hist else {}
        return {"run": self.run_dir.name, "name": self.name, "track": self.meta.get("track"), "character": self.character,
                "done": done, "logs": self._logs(),
                "last_attempt": {k: last.get(k) for k in ("stage", "verdict", "reasons", "parts") if k in last},
                "handoff": self.given and self.given["handoff"], "handoffs_in_run": self.handoffs}

    def _logs(self):
        d = self.run_dir / "logs"
        return sorted(p.name for p in d.glob("*.log")) if d.is_dir() else []

    def gate_result(self, stage):
        hit = [h for h in self.hist if h.get("stage") == stage and h.get("gate_json")]
        if not hit:
            return {"없음": f"{stage} 판정 파일이 시도 이력에 없다"}
        f = self.data / _rel_in_run(self.run_dir, hit[-1]["gate_json"])
        d = json.loads(f.read_text())
        return {k: v for k, v in d.items() if k not in HIDE_GATE_KEYS}

    def attempts(self):
        return [{k: (Path(v).name if k == "gate_json" and v else v) for k, v in h.items()} for h in self.hist]

    def log_tail(self, file, lines=50):
        if file not in self._logs():
            raise WorldError(f"logs/ 에 없는 파일: {file}")
        text = (self.run_dir / "logs" / file).read_text(errors="replace").splitlines()
        return {"file": file, "lines": len(text[-lines:]), "tail": "\n".join(text[-lines:])}

    def s5_tracks(self):
        if not self.given or self.given["handoff"] != "S5":
            return {"해당 없음": "이 인계는 S5 가 아니다"}
        s = self.given["situation"]
        return {"metrics": s["metrics"], "stitch": {k: v for k, v in (s.get("stitch") or {}).items() if k != "source"}}

    def rig_state(self):
        ctx = (self.given or {}).get("context") or {}
        out = {"rig": ctx.get("rig"), "seam_smooth": (ctx.get("rig_repairs") or {}).get("seam_smooth"),
               "rig_history": [r["rig"] for r in ctx.get("rig_history") or []]}
        rp = self.data / "06_rig" / (self.character or "") / "clip_roles.json"
        if self.character and rp.exists():
            from character_config import resolve_clip      # scripts/ — 오케스트레이터와 같은 해석
            key, entry = resolve_clip(json.loads(rp.read_text()), self.name)
            if entry is not None:
                e = json.loads(json.dumps(entry))
                if "accepted" in e:                       # 결정 뒤 정보 · 게임팀 자료 수치가 섞인 사유 — 내보내지 않는다
                    e["accepted"] = [{"gate": a.get("gate"), "date": a.get("date"), "reason": "[가림 — 수용 사유(결정 뒤 정보)]"}
                                     for a in e["accepted"]]
                out["clip_key"], out["roles_entry"] = key, e
        return out

    def view(self):
        return make_view(self.given) if self.given else {"없음": "이 run 은 인계 자리에서 멈추지 않았다"}

    def rules_check(self):
        return _rule_answer(self.given)

    # ------------------------------------------------------------ 계획 · 실행
    def _ctx(self):
        if not self.given:
            raise WorldError("인계 자리에서 멈춘 run 이 아니다")
        if not (self.character and NAME_RE.match(self.character) and NAME_RE.match(self.name)):
            raise WorldError(f"캐릭터 · 이름 형식이 맞지 않는다: {self.character!r} · {self.name!r}")
        rp = self.data / "06_rig" / self.character / "clip_roles.json"
        if not rp.exists():
            raise WorldError(f"역할표가 없다: 06_rig/{self.character}/clip_roles.json")
        from character_config import resolve_clip
        key, _ = resolve_clip(json.loads(rp.read_text()), self.name)
        if key is None or not NAME_RE.match(key):
            raise WorldError(f"역할표에 이 클립이 없다: {self.name}")
        return rp, key

    def steps(self, type, gate=None, role=None, tag=""):
        rp, key = self._ctx()
        py, R = self.python, self.repo
        orch = [py, str(R / "scripts" / "orchestrate.py"), "--motion", "--character", self.character, "--name", self.name, "--resume"]
        why = f"인계 에이전트 제안 · 사람 승인 — {self.given['handoff']}"
        if type == "rebake_ground_align":
            if self.given["handoff"] != "G4-ground":
                raise WorldError("rebake_ground_align 은 G4 바닥 인계에서만")
            first = [py, str(R / "tools" / "review" / "set_clip_option.py"), "--roles", str(rp), "--clip", key,
                     "--set", "bake.ground_align=true", "--reason", why]
            return [self._step(first), self._step(orch + ["--from", "BAKE"])]
        if type == "set_role":
            if role not in ("move", "inplace"):
                raise WorldError("set_role 의 role 은 move · inplace")
            first = [py, str(R / "tools" / "review" / "set_clip_option.py"), "--roles", str(rp), "--clip", key,
                     "--set", f"role={role}", "--reason", why]
            return [self._step(first), self._step(orch)]
        if type == "accept":
            if gate not in ("edges", "sweep", "ground") or self.given["handoff"] != f"G4-{gate}":
                raise WorldError(f"accept 의 gate 는 이 인계({self.given['handoff']})의 부분이어야 한다")
            g4 = [h for h in self.hist if h.get("stage") == "G4" and h.get("gate_json")][-1]
            g4f = self.data / _rel_in_run(self.run_dir, g4["gate_json"])
            first = [py, str(R / "tools" / "review" / "accept_clip.py"), "--roles", str(rp), "--clip", key,
                     "--gate", gate, "--g4", str(g4f), "--reason", why]
            return [self._step(first), self._step(orch)]
        raise WorldError(f"명령 틀이 없는 조치: {type} — 제안만 한다(decide)")

    def _step(self, argv):
        return {"argv": argv, "dry_argv": argv + ["--dry-run"], "env": {"PIPELINE_VOL": str(self.vol)}}

    def precheck(self):
        """실행용 인터프리터가 Blender(mac) 구간 모듈을 불러올 수 있는가 — 목록은 오케스트레이터의 MAC_PY_MODULES 그대로."""
        from orchestrate import MAC_PY_MODULES
        code = ("import importlib.util, json; print(json.dumps({'missing': [m for m in %r if importlib.util.find_spec(m) is None]}))"
                % (list(MAC_PY_MODULES),))
        rc, out = self._subprocess([self.python, "-c", code], {})      # 읽기 전용 탐침 — 실행 runner 와 따로(실행으로 세지 않는다)
        try:
            missing = json.loads(out.strip().splitlines()[-1])["missing"]
        except (ValueError, IndexError, KeyError, TypeError):
            missing = None
        ok = rc == 0 and missing == []
        return {"python": self.python, "modules": list(MAC_PY_MODULES), "missing": missing, "rc": rc, "ok": ok,
                "basis": "scripts/orchestrate.py MAC_PY_MODULES (blender_section_ready)"}

    def check_executable(self):
        if self.data == self.real_data or self.real_data in self.data.parents or self.data in self.real_data.parents:
            raise WorldError(f"1단계는 시험 볼륨 사본에서만 실행한다 — 실제 데이터 {self.real_data} 는 바꾸지 않는다")

    def run(self, argv, env):
        return self.runner(argv, env)

    def _subprocess(self, argv, env):
        import os
        p = subprocess.run(argv, cwd=str(self.repo), env={**os.environ, **env}, capture_output=True, text=True, timeout=1800)
        return p.returncode, p.stdout + p.stderr

    def after(self):
        """실행 뒤 그 인계 부분의 판정 — attempts.json 을 다시 읽는다."""
        self.hist = json.loads((self.run_dir / "attempts.json").read_text())
        g4 = [h for h in self.hist if h.get("stage") == "G4"]
        if not g4 or not self.given or not self.given["handoff"].startswith("G4-"):
            return None
        part = self.given["handoff"][3:]
        return {"verdict": g4[-1].get("verdict"), "part": part, "part_verdict": (g4[-1].get("parts") or {}).get(part)}


class OfflineWorld:
    """평가 세트 사례 하나 — 보여 줄 칸과 규칙만 돌려주고, 계획 · 실행은 흉내만 낸다(아무것도 바꾸지 않는다)."""
    offline = True

    def __init__(self, case):
        self.case_id = case["given"]["id"]
        self.given = case["given"]
        self.roots = {}

    def run_status(self):
        return {"handoff": self.given["handoff"], "모드": OFFLINE_NOTE}

    def gate_result(self, stage):
        return {"제공 안 함": OFFLINE_NOTE}

    attempts = s5_tracks = rig_state = lambda self, *a, **k: {"제공 안 함": OFFLINE_NOTE}

    def log_tail(self, file, lines=50):
        return {"제공 안 함": OFFLINE_NOTE}

    def view(self):
        return make_view(self.given)

    def rules_check(self):
        return _rule_answer(self.given)

    def steps(self, type, gate=None, role=None, tag=""):
        h = self.given["handoff"]
        if type == "rebake_ground_align" and h != "G4-ground":
            raise WorldError("rebake_ground_align 은 G4 바닥 인계에서만")
        if type == "accept" and (gate not in ("edges", "sweep", "ground") or h != f"G4-{gate}"):
            raise WorldError(f"accept 의 gate 는 이 인계({h})의 부분이어야 한다")
        if type == "set_role" and role not in ("move", "inplace"):
            raise WorldError("set_role 의 role 은 move · inplace")
        if type not in ("rebake_ground_align", "accept", "set_role"):
            raise WorldError(f"명령 틀이 없는 조치: {type} — 제안만 한다(decide)")
        sim = ["(오프라인 평가 — 실행 흉내)", type] + [x for x in (gate, role) if x]
        return [{"argv": sim, "dry_argv": sim + ["--dry-run"], "env": {}}]

    def check_executable(self):
        return None

    def precheck(self):
        return None

    def run(self, argv, env):
        return 0, "(오프라인 평가 — 실행 흉내, 아무것도 바꾸지 않았다)"

    def after(self):
        return None
