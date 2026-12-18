"""공통 제한, 안전한 파일 처리와 비밀값 없는 오류 코드. Python 3.8+."""

import contextlib
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid
from dataclasses import dataclass

VERSION = 1
BODY_LIMIT = 16 * 1024
JSON_LIMIT = 256 * 1024
NOTICE_LIMIT = 200
MAX_HOPS = 4
HOURLY_LIMIT = 60
TOTAL_LIMIT = 256
TIMEOUT = 5.0
TTL_SECONDS = 3600
STATES = frozenset(("queued", "delivered", "processed", "held", "refused",
                    "expired", "uncertain"))
AGENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}\Z")
UTC = dt.timezone.utc


class BridgeError(Exception):
    """본문, 키, endpoint를 포함하지 않는 고정 오류 코드만 전달한다."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Delivery:
    state: str
    reason: str


def now_utc():
    return dt.datetime.now(UTC)


def iso_utc(value=None):
    return (value or now_utc()).astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_utc(value):
    if not isinstance(value, str) or not value.endswith(("Z", "+00:00")):
        raise BridgeError("invalid_utc")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise BridgeError("invalid_utc")
    if parsed.tzinfo is None or parsed.utcoffset() != dt.timedelta(0):
        raise BridgeError("invalid_utc")
    return parsed


def agent_id(value):
    if not isinstance(value, str) or AGENT_RE.fullmatch(value) is None:
        raise BridgeError("invalid_agent_id")
    return value


def uuid_text(value, version=None):
    try:
        parsed = uuid.UUID(value) if isinstance(value, str) else None
    except (ValueError, AttributeError):
        parsed = None
    if parsed is None or str(parsed) != value or (version and parsed.version != version):
        raise BridgeError("invalid_uuid")
    return value


def identity_key(identity):
    return agent_id(identity["agent_id"]) + "@" + uuid_text(identity["session_id"])


def checked_path(path):
    # 금지 경로는 열기 전에 검사한다. 심볼릭 링크 별칭도 정규화 후 재검사한다.
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    forbidden = (".claude", ".codex", "cc-socks")
    if any(part in forbidden for part in path.parts):
        raise BridgeError("forbidden_path")
    if any(part in forbidden for part in path.resolve().parts):
        raise BridgeError("forbidden_path")
    return path


def bridge_home(value=None):
    home = checked_path(value if value is not None else
                        os.environ.get("BRIDGE_HOME", "~/.brain_bridge"))
    if home == Path(home.anchor):
        raise BridgeError("invalid_home")
    return home


def secure_dir(path):
    path = checked_path(path)
    if path.is_symlink():
        raise BridgeError("symlink_refused")
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        try:
            directory.mkdir(mode=0o700)
        except FileExistsError:
            pass
    if path.is_symlink() or not path.is_dir():
        raise BridgeError("invalid_directory")
    path.chmod(0o700)
    return path


def secure_open(path, flags, mode=0o600):
    path = checked_path(path)
    try:
        fd = os.open(str(path), flags | getattr(os, "O_NOFOLLOW", 0), mode)
    except OSError:
        raise BridgeError("file_unavailable")
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
        os.close(fd)
        raise BridgeError("insecure_file")
    return fd


def read_bytes(path, limit=JSON_LIMIT):
    fd = secure_open(path, os.O_RDONLY)
    with os.fdopen(fd, "rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise BridgeError("file_too_large")
    return data


def canonical_json(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError):
        raise BridgeError("invalid_json")


def _unique_pairs(pairs):
    obj = {}
    for name, value in pairs:
        if name in obj:
            raise BridgeError("duplicate_json_field")
        obj[name] = value
    return obj


def load_json(data):
    try:
        return json.loads(data, object_pairs_hook=_unique_pairs,
                          parse_constant=lambda unused: _bad_json())
    except (ValueError, UnicodeError, RecursionError):
        raise BridgeError("invalid_json")


def _bad_json():
    raise BridgeError("invalid_json")


def atomic_write(path, data, overwrite=True):
    path = checked_path(path)
    secure_dir(path.parent)
    fd, temporary = tempfile.mkstemp(prefix=".bridge-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if not overwrite and path.exists():
            raise BridgeError("duplicate_mailbox")
        os.replace(temporary, str(path))
        # rename 이후 디렉터리도 동기화한다. 일부 파일시스템은 이를 지원하지 않는다.
        directory_fd = os.open(str(path.parent), os.O_RDONLY)
        try:
            try:
                os.fsync(directory_fd)
            except OSError:
                pass
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextlib.contextmanager
def json_lock(path):
    path = checked_path(path)
    secure_dir(path.parent)
    fd = secure_open(str(path) + ".lock", os.O_CREAT | os.O_RDWR)
    with os.fdopen(fd, "a+b") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def read_json_file(path, default=None):
    if not Path(path).exists():
        return {} if default is None else default
    return load_json(read_bytes(path))


def test_environment():
    # 1단계 시제품은 운영 연결을 열지 않는다. 기본값도 오프라인 시험이다.
    if os.environ.get("BRIDGE_ENV", "test") != "test":
        raise BridgeError("offline_only")


def contained(path, home):
    candidate = checked_path(path).resolve()
    try:
        candidate.relative_to(bridge_home(home).resolve())
    except ValueError:
        raise BridgeError("outside_test_home")
    return candidate
