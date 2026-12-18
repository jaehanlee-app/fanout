"""절대경로의 시험 스텁에만 queue를 호출한다. 본문은 argv/env에 넣지 않는다."""

import os
import subprocess

from config import TIMEOUT, BridgeError, Delivery, bridge_home
from notice import validate
from registry import guard_transport


def deliver(target, notification, home, timeout=TIMEOUT):
    guard_transport(target, home)
    if target.product != "codex":
        raise BridgeError("wrong_adapter")
    validate(notification)
    if timeout <= 0:
        raise BridgeError("invalid_timeout")
    root = str(bridge_home(home))
    argv = [target.entrypoint, "queue", "--thread", target.session_id,
            "--message", notification]
    if target.endpoint:
        argv.extend(["--remote", target.endpoint])
    # 세션 토큰이나 사용자 비밀 환경변수를 상속하지 않는다.
    environment = {"PATH": os.defpath, "HOME": root, "BRIDGE_HOME": root,
                   "BRIDGE_ENV": "test", "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONIOENCODING": "utf-8"}
    try:
        result = subprocess.run(argv, shell=False, check=False, timeout=timeout,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, cwd=root, env=environment)
    except subprocess.TimeoutExpired:
        return Delivery("uncertain", "queue_timeout")
    except OSError:
        return Delivery("refused", "queue_unavailable")
    if result.returncode == 0:
        return Delivery("delivered", "queue_accepted")
    if result.returncode < 0:
        return Delivery("uncertain", "queue_interrupted")
    return Delivery("refused", "queue_rejected")
