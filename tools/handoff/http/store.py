"""상태 파일 · run 잠금 · 재시작 훑기 · 일회용 승인 코드.

상태 파일: <데이터 뿌리>/runs/<run>/handoff/http_<id>.json — 임시 파일에 쓰고 os.replace(0600). 서버 메모리는 그 사본이다.
run 잠금: runs/<run>/handoff/.http_lock(O_CREAT|O_EXCL, 안에 인계 id) — 끝나지 않은 인계가 있는 run 에 새 인계를 받지 않는다.
  잠금의 주인 인계가 상태 파일에 없거나 끝난 상태면 죽은 잠금이다 — 서버 시작 때(훑기 뒤) 지우고, 새 요청 때도 지우고 다시 잡는다.
승인 코드: 서버가 승인 대기마다 만들어 표준 출력에만 찍는다. 상태 파일에는 sha256 만. 대조는 hmac.compare_digest.
  틀린 횟수가 CODE_MAX_FAILURES 에 닿으면 그 승인 대기는 무효(invalidated). 서버를 다시 켜면 살아 있는 승인 대기마다 새로 만든다
  (옛 코드는 sha 가 바뀌어 통과하지 않는다). 코드 문자열은 이 모듈 밖으로 반환값 하나로만 나간다 — 저장 · 로그 0.
"""
import hashlib
import hmac
import json
import os
import secrets
import threading
from datetime import datetime
from pathlib import Path

LIVE = ("queued", "running", "awaiting_approval", "executing")
TERMINAL = ("decided", "rejected", "expired", "stale", "invalidated", "completed", "changed", "escalated", "unverified",
            "stopped", "error", "interrupted")
CODE_MAX_FAILURES = 5
LOCK_NAME = ".http_lock"


class Busy(Exception):
    pass


def code_sha(code):
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def code_matches(code, sha):
    return isinstance(code, str) and isinstance(sha, str) and hmac.compare_digest(code_sha(code), sha)


def _iso(t):
    return t.isoformat(timespec="seconds")


class Store:
    def __init__(self, data_root, now_fn=datetime.now, log=None):
        self.data = Path(data_root).resolve()
        self.now = now_fn
        self.log = log or (lambda *_: None)
        self.lock = threading.RLock()
        self.items = {}

    # ------------------------------------------------------------ 상태 파일
    def handoff_dir(self, run):
        return self.data / "runs" / run / "handoff"

    def path(self, st):
        return self.handoff_dir(st["run"]) / f"http_{st['id']}.json"

    def save(self, st):
        st["updated_at"] = _iso(self.now())
        p = self.path(st)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".tmp{os.getpid()}_{threading.get_ident()}")
        fd = os.open(str(tmp), os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)

    def new(self, run, handoff, character):
        now = _iso(self.now())
        st = {"id": f"h{self.now():%Y%m%d%H%M%S}{secrets.token_hex(3)}", "run": run, "handoff": handoff,
              "character": character, "state": "queued", "created_at": now, "updated_at": now, "history": [],
              "records": [], "code_failures": 0}
        st["history"].append({"at": now, "to": "queued"})
        return st

    def move(self, st, to, why=None, **fields):
        """상태 전이 — 기록에 남기고 바로 파일에 쓴다. 끝난 상태로 가면 run 잠금을 놓는다."""
        with self.lock:
            st.update(fields)
            st["history"].append({"at": _iso(self.now()), "from": st["state"], "to": to, **({"why": why} if why else {})})
            st["state"] = to
            self.save(st)
            if to in TERMINAL:
                self.release(st["run"], st["id"])

    def get(self, hid):
        return self.items.get(hid)

    # ------------------------------------------------------------ 승인 코드
    def issue_code(self, st):
        """새 코드를 만들어 sha 만 상태에 적는다. 반환한 코드는 부른 쪽이 표준 출력에만 찍는다."""
        code = secrets.token_urlsafe(9)
        with self.lock:
            st["code_sha256"] = code_sha(code)
            st["code_failures"] = 0
            st["code_issued_at"] = _iso(self.now())
            self.save(st)
        return code

    # ------------------------------------------------------------ run 잠금
    def lock_path(self, run):
        return self.handoff_dir(run) / LOCK_NAME

    def _lock_owner(self, run):
        try:
            return json.loads(self.lock_path(run).read_text()).get("id")
        except (OSError, ValueError, AttributeError):
            return None

    def lock_dead(self, run):
        owner = self._lock_owner(run)
        st = self.items.get(owner) if owner else None
        return st is None or st["state"] in TERMINAL

    def acquire(self, run, hid):
        p = self.lock_path(run)
        p.parent.mkdir(parents=True, exist_ok=True)
        for attempt in (1, 2):
            try:
                fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                if attempt == 1 and self.lock_dead(run):
                    self.log(f"죽은 run 잠금 정리 — run {run} (주인 {self._lock_owner(run)})")
                    p.unlink(missing_ok=True)
                    continue
                raise Busy(f"run {run} 에 끝나지 않은 인계가 있다 (주인 {self._lock_owner(run)})")
            with os.fdopen(fd, "w") as f:
                json.dump({"id": hid, "pid": os.getpid(), "at": _iso(self.now())}, f)
            return
        raise Busy(f"run {run} 잠금을 잡지 못했다")

    def release(self, run, hid):
        if self._lock_owner(run) == hid:
            try:
                self.lock_path(run).unlink()
            except FileNotFoundError:
                pass

    # ------------------------------------------------------------ 재시작 훑기
    def scan(self):
        """서버 시작 때 — 상태 파일을 읽고, 실행 중이던 것은 interrupted(다시 실행하지 않는다), 죽은 잠금을 지운다.
        반환: 살아 있는 승인 대기 목록(부른 쪽이 새 승인 코드를 만들어 찍는다)."""
        runs = self.data / "runs"
        for p in sorted(runs.glob("*/handoff/http_*.json")) if runs.is_dir() else []:
            try:
                st = json.loads(p.read_text())
            except (OSError, ValueError):
                self.log(f"상태 파일을 읽지 못했다 — 건너뜀: {p.parent.parent.name}/{p.name}")
                continue
            self.items[st["id"]] = st
        for st in self.items.values():
            if st["state"] in ("queued", "running", "executing"):
                self.move(st, "interrupted", "서버가 다시 켜졌다 — 그때 진행 중이었다. 다시 실행하지 않는다, 실행 여부는 사람이 확인")
        for lk in sorted(runs.glob(f"*/handoff/{LOCK_NAME}")) if runs.is_dir() else []:
            run = lk.parent.parent.name
            if self.lock_dead(run):
                self.log(f"죽은 run 잠금 정리 — run {run} (주인 {self._lock_owner(run)})")
                lk.unlink()
        return [st for st in self.items.values() if st["state"] == "awaiting_approval"]
