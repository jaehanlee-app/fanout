"""가짜 Unix inbox에 알림 한 줄만 보낸다. 인증 시도와 재전송은 없다."""

import errno
import socket
import time

from config import TIMEOUT, BridgeError, Delivery, canonical_json, load_json
from notice import validate
from registry import guard_transport

RESPONSE_LIMIT = 4096


def _response(data):
    if not data:
        return Delivery("delivered", "socket_write_completed")
    try:
        response = load_json(data)
    except BridgeError:
        return Delivery("uncertain", "invalid_socket_response")
    if not isinstance(response, dict):
        return Delivery("uncertain", "invalid_socket_response")
    status = response.get("status")
    if (status in ("auth_required", "authentication_required") or
            response.get("type") in ("auth_required", "authentication_required") or
            response.get("error") in ("auth_required", "authentication_required") or
            (response.get("type") == "auth" and response.get("required") is True)):
        return Delivery("queued", "auth_required_mailbox_only")
    if status in ("delivered", "accepted", "ok"):
        return Delivery("delivered", "notice_accepted")
    if status in ("held", "refused", "expired"):
        return Delivery(status, "inbox_" + status)
    return Delivery("uncertain", "unknown_socket_response")


def deliver(target, notification, home, timeout=TIMEOUT):
    guard_transport(target, home)
    if target.product != "claude":
        raise BridgeError("wrong_adapter")
    validate(notification)
    if timeout <= 0:
        raise BridgeError("invalid_timeout")
    if not target.endpoint:
        return Delivery("refused", "missing_socket")
    frame = {"type": "user", "message": {"role": "user", "content": notification}}
    deadline = time.monotonic() + timeout
    sent = False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            def remaining():
                value = deadline - time.monotonic()
                if value <= 0:
                    raise socket.timeout()
                client.settimeout(value)
            remaining()
            client.connect(target.endpoint)
            remaining()
            # 실패해도 일부 바이트가 상대에 도착했을 수 있다.
            sent = True
            client.sendall(canonical_json(frame) + b"\n")
            data = bytearray()
            while b"\n" not in data:
                remaining()
                chunk = client.recv(min(1024, RESPONSE_LIMIT + 1 - len(data)))
                if not chunk:
                    return _response(bytes(data))
                data.extend(chunk)
                if len(data) > RESPONSE_LIMIT:
                    return Delivery("uncertain", "socket_response_too_large")
            line, extra = bytes(data).split(b"\n", 1)
            if extra.strip():
                return Delivery("uncertain", "multiple_socket_responses")
            return _response(line)
    except socket.timeout:
        return Delivery("uncertain", "socket_timeout")
    except OSError as error:
        if not sent and error.errno in (errno.ENOENT, errno.ECONNREFUSED, errno.EACCES, errno.EPERM):
            return Delivery("refused", "socket_unavailable")
        return Delivery("uncertain" if sent else "refused", "socket_error")
