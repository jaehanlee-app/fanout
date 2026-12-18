"""수신자까지 HMAC에 묶인 엄격한 데이터 봉투와 에이전트 키."""

import copy
import datetime as dt
import hashlib
import hmac
import os
import re
import secrets
import uuid

from config import (BODY_LIMIT, MAX_HOPS, TTL_SECONDS, VERSION, BridgeError,
                    agent_id, bridge_home, canonical_json, iso_utc, now_utc,
                    parse_utc, read_bytes, secure_dir, secure_open, uuid_text)

FIELDS = frozenset(("version", "message_id", "conversation_id", "reply_to",
                    "sender", "recipient", "kind", "body", "expires_at",
                    "hop_count", "max_hops", "created_at", "auth"))
IDENTITY_FIELDS = frozenset(("agent_id", "session_id"))
AUTH_FIELDS = frozenset(("key_id", "signature"))


def key_path(agent, home=None):
    return bridge_home(home) / "keys" / (agent_id(agent) + ".key")


def init_key(agent, home=None):
    root = secure_dir(bridge_home(home))
    secure_dir(root / "keys")
    path = key_path(agent, root)
    if path.exists():
        raise BridgeError("key_exists")
    fd = secure_open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    with os.fdopen(fd, "wb") as stream:
        stream.write(secrets.token_bytes(32))
        stream.flush()
        os.fsync(stream.fileno())
    return agent_id(agent)


def load_key(agent, home=None):
    key = read_bytes(key_path(agent, home), limit=32)
    if len(key) != 32:
        raise BridgeError("invalid_key")
    return key


def _key_id(key):
    return hashlib.sha256(key).hexdigest()[:16]


def signing_bytes(value):
    unsigned = copy.deepcopy(value)
    unsigned["auth"].pop("signature", None)
    return canonical_json(unsigned)


def sign(value, home=None):
    result = copy.deepcopy(value)
    key = load_key(result["sender"]["agent_id"], home)
    result["auth"] = {"key_id": _key_id(key), "signature": ""}
    result["auth"]["signature"] = hmac.new(
        key, signing_bytes(result), hashlib.sha256).hexdigest()
    return result


def validate_shape(value, body_limit=BODY_LIMIT):
    if not isinstance(value, dict) or set(value) != FIELDS:
        raise BridgeError("envelope_fields")
    if type(value["version"]) is not int or value["version"] != VERSION:
        raise BridgeError("envelope_version")
    uuid_text(value["message_id"], version=4)
    uuid_text(value["conversation_id"])
    if value["reply_to"] is not None:
        uuid_text(value["reply_to"], version=4)
    for name in ("sender", "recipient"):
        identity = value[name]
        if not isinstance(identity, dict) or set(identity) != IDENTITY_FIELDS:
            raise BridgeError("identity_fields")
        agent_id(identity["agent_id"])
        uuid_text(identity["session_id"])
    if value["kind"] != "data":
        raise BridgeError("data_only")
    if not isinstance(value["body"], str):
        raise BridgeError("invalid_body")
    try:
        size = len(value["body"].encode("utf-8"))
    except UnicodeError:
        raise BridgeError("invalid_body")
    if size > body_limit:
        raise BridgeError("body_too_large")
    for name in ("hop_count", "max_hops"):
        if type(value[name]) is not int or value[name] < (1 if name == "max_hops" else 0):
            raise BridgeError("invalid_hops")
    created = parse_utc(value["created_at"])
    expires = parse_utc(value["expires_at"])
    if created >= expires:
        raise BridgeError("invalid_lifetime")
    auth = value["auth"]
    if not isinstance(auth, dict) or set(auth) != AUTH_FIELDS:
        raise BridgeError("auth_fields")
    for name, length in (("key_id", 16), ("signature", 64)):
        if not isinstance(auth[name], str) or re.fullmatch("[0-9a-f]{%d}" % length,
                                                         auth[name]) is None:
            raise BridgeError("invalid_auth")


def verify(value, recipient, home=None, body_limit=BODY_LIMIT, at=None):
    validate_shape(value, body_limit)
    key = load_key(value["sender"]["agent_id"], home)
    actual = hmac.new(key, signing_bytes(value), hashlib.sha256).hexdigest()
    if (not hmac.compare_digest(value["auth"]["key_id"], _key_id(key)) or
            not hmac.compare_digest(value["auth"]["signature"], actual)):
        raise BridgeError("bad_signature")
    if value["recipient"] != recipient:
        raise BridgeError("wrong_recipient")
    current = at or now_utc()
    if parse_utc(value["expires_at"]) <= current:
        raise BridgeError("expired")
    if parse_utc(value["created_at"]) > current + dt.timedelta(seconds=30):
        raise BridgeError("future_message")
    return copy.deepcopy(value)


def create(sender, recipient, body, home=None, conversation=None, reply_to=None,
           expires_at=None, max_hops=MAX_HOPS):
    created = now_utc()
    value = {
        "version": VERSION, "message_id": str(uuid.uuid4()),
        "conversation_id": conversation or str(uuid.uuid4()), "reply_to": reply_to,
        "sender": dict(sender), "recipient": dict(recipient), "kind": "data",
        "body": body, "expires_at": expires_at or iso_utc(
            created + dt.timedelta(seconds=TTL_SECONDS)),
        "hop_count": 0, "max_hops": max_hops, "created_at": iso_utc(created),
        "auth": {},
    }
    value = sign(value, home)
    validate_shape(value)
    return value
