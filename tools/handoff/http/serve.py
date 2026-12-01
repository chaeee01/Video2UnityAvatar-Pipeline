#!/usr/bin/env python3
"""인계 HTTP 승인 창구 — 서버 시작. 사람이 자기 터미널에서 띄운다(승인 코드가 이 터미널에만 찍힌다).

  ~/.venvs/handoff-http/bin/python tools/handoff/http/serve.py --data-root <볼륨>/data --model <모델> \\
      [--prompt-version agent_v2] [--exec-python /usr/bin/python3] [--port 8765] [--expire-hours 12] [--max-handoffs 3]

· 127.0.0.1 에만 묶는다 — --host 가 다르면 띄우지 않는다(종료 코드 1).
· 토큰: 시작 때 새로 만들어 ~/.config/v2ua-handoff/token(0600)에 둔다. 화면에 찍지 않는다. 정상 종료 때 지운다
  (강제 종료로 남은 파일은 다음 시작 때 새 토큰으로 덮는다). 환경 변수로 받는 길은 없다.
· 실제 데이터(기본 ~/data — --real-data) 안의 데이터 뿌리로는 띄우지 않는다.
· 승인 시간 제한 · 서버 전체 인계 상한은 시작 인자로만 바꾼다. 요청 본문으로 바꿀 수 있는 설정은 없다.
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != HERE]   # 스크립트 폴더(app · models …)가 다른 모듈을 가리지 않게
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

DEFAULT_TOKEN = Path.home() / ".config" / "v2ua-handoff" / "token"
HOST = "127.0.0.1"


def write_token(path, token):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    fd = os.open(str(tmp), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token)
    os.replace(tmp, path)
    if (path.stat().st_mode & 0o777) != 0o600:
        raise OSError("토큰 파일 권한이 0600 이 아니다")


def remove_token(path, token):
    """이 서버가 쓴 토큰일 때만 지운다(다른 서버가 덮었으면 그대로 둔다)."""
    try:
        if Path(path).read_text() == token:
            Path(path).unlink()
    except FileNotFoundError:
        pass


def _uvicorn(app, host, port):
    import uvicorn
    uvicorn.run(app, host=host, port=port, access_log=False, log_level="warning")


def main(argv=None, token_path=DEFAULT_TOKEN, run_server=_uvicorn, out=print, model_factory=None):
    from handoff.agent import record as RC
    from handoff.agent.main import add_limit_args, limits_from, make_model
    from handoff.agent.prompt import REPO, system_prompt

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", required=True, help="<볼륨>/data (시험 볼륨 사본)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt-version", default="agent_v2")
    ap.add_argument("--exec-python", help="실행 단계의 인터프리터 — 절대 경로 (agent/main.py 와 같은 뜻)")
    ap.add_argument("--real-data", help="실제 데이터 뿌리(실행 금지) — 기본 ~/data")
    ap.add_argument("--host", default=HOST, help="127.0.0.1 만 받는다")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--expire-hours", type=float, default=12.0, help="승인 시간 제한 (기본 12시간)")
    ap.add_argument("--max-handoffs", type=int, default=3, help="서버 한 번 시작에 받는 인계 수 (넘으면 429)")
    add_limit_args(ap)
    a = ap.parse_args(argv)
    if a.host != HOST:
        out(f"[오류] --host 는 {HOST} 만 받는다(루프백 전용): {a.host!r} — 띄우지 않았다")
        return 1
    if not (1 <= a.port <= 65535) or a.expire_hours <= 0 or a.max_handoffs < 1:
        out("[오류] --port · --expire-hours · --max-handoffs 값이 범위 밖이다")
        return 1
    data = Path(a.data_root).resolve()
    real = Path(a.real_data or (Path.home() / "data")).resolve()
    if data.name != "data" or not (data / "runs").is_dir():
        out(f"[오류] 데이터 뿌리는 runs/ 가 있는 <볼륨>/data 여야 한다: {a.data_root}")
        return 1
    if data == real or real in data.parents or data in real.parents:
        out(f"[오류] 실제 데이터 {real} 로는 띄우지 않는다 — 시험 볼륨 사본에서만")
        return 1
    try:
        system_prompt(a.prompt_version)
        factory = model_factory or (lambda: make_model(a.model))
        factory()                                                # 키 · 단가 · SDK 를 시작 때 확인 — 키 값은 메시지에 없다
    except Exception as e:
        out(f"[오류] 모델 · 프롬프트를 준비하지 못했다: {e}")
        return 1

    from handoff.http.app import Config, create_app
    token = secrets.token_urlsafe(32)
    write_token(token_path, token)
    shown = "$HOME/" + str(Path(token_path).relative_to(Path.home())) if Path(token_path).is_relative_to(Path.home()) \
        else str(token_path)
    app = None
    try:
        app = create_app(Config(data_root=data, repo=REPO, token=token, model_factory=factory, model_name=a.model,
                                prompt_version=a.prompt_version, commit=RC.repo_commit(REPO), exec_python=a.exec_python,
                                real_data=real, limits=limits_from(a), expire_hours=a.expire_hours,
                                max_handoffs=a.max_handoffs, port=a.port, token_display=shown, out=out))
        out(f"인계 HTTP 승인 창구 — http://{HOST}:{a.port} · 토큰 파일 {shown}(0600, 종료 때 지운다) · "
            f"승인 시간 제한 {a.expire_hours}시간 · 인계 상한 {a.max_handoffs}건")
        run_server(app, HOST, a.port)
    finally:
        remove_token(token_path, token)
        if app is not None:
            app.state.jobs.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
