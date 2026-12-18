"""전체 봉투의 정본 저장소. 원장 예약 후 임시 파일 + rename으로 쓴다."""

from config import (agent_id, atomic_write, bridge_home, canonical_json,
                    load_json, read_bytes, secure_dir, uuid_text)


def message_path(recipient, message_id, home=None):
    return bridge_home(home) / "mailbox" / agent_id(recipient) / (
        uuid_text(message_id, version=4) + ".json")


def write(value, home=None):
    root = secure_dir(bridge_home(home))
    secure_dir(root / "mailbox")
    path = message_path(value["recipient"]["agent_id"], value["message_id"], root)
    secure_dir(path.parent)
    atomic_write(path, canonical_json(value), overwrite=False)
    return path


def read(recipient, message_id, home=None):
    return load_json(read_bytes(message_path(recipient, message_id, home)))
