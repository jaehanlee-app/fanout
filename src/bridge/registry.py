"""명시적 세션 등록. 동일 이름이 여럿이면 name@UUID로만 선택한다."""

import datetime as dt
from dataclasses import dataclass
import os
from pathlib import Path

from config import (TTL_SECONDS, BridgeError, agent_id, atomic_write,
                    bridge_home, canonical_json, checked_path, contained,
                    json_lock, iso_utc, now_utc, parse_utc, read_json_file,
                    test_environment, uuid_text)

FIELDS = frozenset(("product", "session_id", "endpoint", "entrypoint",
                    "generation", "expires_at", "test_only"))


def split_selector(selector):
    if not isinstance(selector, str):
        raise BridgeError("invalid_selector")
    parts = selector.split("@")
    if len(parts) > 2:
        raise BridgeError("invalid_selector")
    return agent_id(parts[0]), uuid_text(parts[1]) if len(parts) == 2 else None


@dataclass(frozen=True)
class Target:
    agent_id: str
    product: str
    session_id: str
    endpoint: str
    entrypoint: str
    generation: int
    expires_at: str
    test_only: bool

    @property
    def identity(self):
        return {"agent_id": self.agent_id, "session_id": self.session_id}

    @property
    def selector(self):
        return self.agent_id + "@" + self.session_id


def validate_record(record):
    if not isinstance(record, dict) or set(record) != FIELDS:
        raise BridgeError("registry_fields")
    if record["product"] not in ("claude", "codex"):
        raise BridgeError("invalid_product")
    uuid_text(record["session_id"])
    if type(record["generation"]) is not int or record["generation"] < 1:
        raise BridgeError("invalid_generation")
    if type(record["test_only"]) is not bool:
        raise BridgeError("invalid_test_flag")
    parse_utc(record["expires_at"])
    for field in ("endpoint", "entrypoint"):
        value = record[field]
        if not isinstance(value, str) or len(value) > 1024 or any(
                ord(char) < 32 for char in value):
            raise BridgeError("invalid_endpoint")
    if record["product"] == "claude":
        if record["endpoint"]:
            checked_path(record["endpoint"])
        if record["entrypoint"] not in ("cli", "inbox", "desktop"):
            raise BridgeError("invalid_entrypoint")
    else:
        if not os.path.isabs(record["entrypoint"]):
            raise BridgeError("absolute_codex_required")
        checked_path(record["entrypoint"])
        endpoint = record["endpoint"]
        if any(part in (".claude", ".codex", "cc-socks") for part in
               endpoint.replace(":", "/").split("/")):
            raise BridgeError("forbidden_path")


def guard_transport(target, home):
    test_environment()
    if not target.test_only:
        raise BridgeError("production_target")
    if parse_utc(target.expires_at) <= now_utc():
        raise BridgeError("registration_expired")
    if target.product == "claude":
        if target.endpoint:
            contained(target.endpoint, home)
    else:
        contained(target.entrypoint, home)
        if target.endpoint and not target.endpoint.startswith("mock://"):
            raise BridgeError("test_endpoint_required")


class Registry:
    def __init__(self, home=None):
        self.home = bridge_home(home)
        self.path = self.home / "registry.json"

    def records(self):
        records = read_json_file(self.path)
        if not isinstance(records, dict):
            raise BridgeError("registry_fields")
        for selector, record in records.items():
            unused, session = split_selector(selector)
            validate_record(record)
            if session and session != record["session_id"]:
                raise BridgeError("registry_session_mismatch")
        return records

    def register(self, name, product, session_id, endpoint="", entrypoint=None,
                 generation=None, expires_at=None, test_only=False):
        name = agent_id(name)
        session_id = uuid_text(session_id)
        if entrypoint is None:
            entrypoint = "cli" if product == "claude" else ""
        with json_lock(self.path):
            records = self.records()
            matches = [(key, value) for key, value in records.items()
                       if split_selector(key)[0] == name]
            previous = next((value for unused, value in matches
                             if value["session_id"] == session_id), None)
            new_generation = generation if generation is not None else (
                previous["generation"] + 1 if previous else 1)
            if previous and new_generation <= previous["generation"]:
                raise BridgeError("stale_generation")
            record = dict(product=product, session_id=session_id, endpoint=endpoint,
                          entrypoint=entrypoint, generation=new_generation,
                          expires_at=expires_at or iso_utc(now_utc() + dt.timedelta(
                              seconds=TTL_SECONDS)), test_only=test_only)
            validate_record(record)
            if matches and (len(matches) > 1 or matches[0][1]["session_id"] != session_id):
                for old_key, old_value in matches:
                    del records[old_key]
                    records[name + "@" + old_value["session_id"]] = old_value
                key = name + "@" + session_id
            else:
                key = matches[0][0] if matches else name
            records[key] = record
            atomic_write(self.path, canonical_json(records))
        return Target(agent_id=name, **record)

    def get(self, selector, session_id=None):
        name, pinned = split_selector(selector)
        if session_id is not None:
            uuid_text(session_id)
            if pinned and pinned != session_id:
                raise BridgeError("wrong_session")
            pinned = session_id
        matches = [value for key, value in self.records().items()
                   if split_selector(key)[0] == name and
                   (pinned is None or value["session_id"] == pinned)]
        if not matches:
            raise BridgeError("unregistered")
        if len(matches) != 1:
            raise BridgeError("ambiguous_session")
        target = Target(agent_id=name, **matches[0])
        guard_transport(target, self.home)
        return target

    def unchanged(self, target):
        if self.get(target.selector) != target:
            raise BridgeError("stale_registration")
