"""SQLite 원장: 중복, 계보, 발신 총량과 한 번뿐인 전송 시도를 직렬화한다."""

import contextlib
import copy
import hashlib
import os
import sqlite3
import time
import uuid

from config import (HOURLY_LIMIT, MAX_HOPS, STATES, TOTAL_LIMIT, BridgeError,
                    bridge_home, canonical_json, identity_key, iso_utc,
                    now_utc, parse_utc, secure_dir, secure_open, uuid_text)

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    recipient TEXT NOT NULL, message_id TEXT NOT NULL,
    sender TEXT NOT NULL, sender_session TEXT NOT NULL,
    recipient_agent TEXT NOT NULL, recipient_session TEXT NOT NULL,
    sender_generation INTEGER NOT NULL, recipient_generation INTEGER NOT NULL,
    conversation_id TEXT NOT NULL, reply_to TEXT, lineage_id TEXT NOT NULL,
    parent_recipient TEXT, hop_count INTEGER NOT NULL, max_hops INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN
        ('queued','delivered','processed','held','refused','expired','uncertain')),
    reason TEXT NOT NULL, attempted INTEGER NOT NULL DEFAULT 0,
    accepted_at REAL NOT NULL, expires_at TEXT NOT NULL,
    envelope_digest TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (recipient, message_id)
);
CREATE INDEX IF NOT EXISTS by_id ON messages(message_id);
CREATE INDEX IF NOT EXISTS sender_rate ON messages(sender, accepted_at);
CREATE INDEX IF NOT EXISTS conversation ON messages(conversation_id);
CREATE TABLE IF NOT EXISTS acknowledgements (
    ack_id TEXT PRIMARY KEY, message_id TEXT NOT NULL,
    recipient TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind = 'ack'),
    state TEXT NOT NULL CHECK(state = 'processed'), created_at TEXT NOT NULL,
    UNIQUE(recipient, message_id, state),
    FOREIGN KEY (recipient, message_id) REFERENCES messages(recipient, message_id)
);
"""


class Ledger:
    def __init__(self, home=None, hourly_limit=HOURLY_LIMIT, total_limit=TOTAL_LIMIT):
        if any(type(value) is not int or value < 1 for value in (hourly_limit, total_limit)):
            raise BridgeError("invalid_limit")
        self.home = secure_dir(bridge_home(home))
        self.path = self.home / "ledger.sqlite"
        self.hourly_limit = hourly_limit
        self.total_limit = total_limit
        fd = secure_open(self.path, os.O_CREAT | os.O_RDWR)
        os.close(fd)
        with self.connection() as db:
            db.executescript(SCHEMA)

    @contextlib.contextmanager
    def connection(self):
        fd = secure_open(self.path, os.O_RDWR)
        os.close(fd)
        db = sqlite3.connect(str(self.path), timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
        finally:
            db.close()

    @contextlib.contextmanager
    def transaction(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def enqueue(self, value, sender_generation=1, recipient_generation=1):
        value = copy.deepcopy(value)
        recipient = identity_key(value["recipient"])
        sender = identity_key(value["sender"])
        timestamp = time.time()
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM messages WHERE recipient=? AND message_id=?",
                          (recipient, value["message_id"])).fetchone():
                raise BridgeError("duplicate")
            if (db.execute("SELECT 1 FROM messages WHERE message_id=?",
                           (value["message_id"],)).fetchone() or
                    db.execute("SELECT 1 FROM acknowledgements WHERE ack_id=?",
                               (value["message_id"],)).fetchone()):
                raise BridgeError("message_id_collision")
            parent = None
            if value["reply_to"]:
                if db.execute("SELECT 1 FROM acknowledgements WHERE ack_id=?",
                              (value["reply_to"],)).fetchone():
                    raise BridgeError("reply_to_ack")
                parents = db.execute("SELECT * FROM messages WHERE message_id=?",
                                     (value["reply_to"],)).fetchall()
                if len(parents) != 1:
                    raise BridgeError("unknown_or_ambiguous_parent")
                parent = parents[0]
                if parent["recipient"] != sender:
                    raise BridgeError("parent_sender_mismatch")
                if parent["state"] not in ("delivered", "processed"):
                    raise BridgeError("parent_not_accepted")
                if parse_utc(parent["expires_at"]) <= now_utc():
                    raise BridgeError("parent_expired")
            elif db.execute("SELECT 1 FROM messages WHERE conversation_id=?",
                            (value["conversation_id"],)).fetchone():
                raise BridgeError("reply_required")
            # caller의 hop_count는 사용하지 않는다. 대화 UUID를 갈아도 부모 계보가 우선한다.
            value["hop_count"] = parent["hop_count"] + 1 if parent else 1
            value["max_hops"] = min(MAX_HOPS, value["max_hops"],
                                    parent["max_hops"] if parent else MAX_HOPS)
            if value["hop_count"] > value["max_hops"]:
                raise BridgeError("hop_limit")
            if parent:
                value["conversation_id"] = parent["conversation_id"]
            count = db.execute("SELECT COUNT(*) FROM messages WHERE sender=?",
                               (value["sender"]["agent_id"],)).fetchone()[0]
            if count >= self.total_limit:
                raise BridgeError("total_limit")
            hourly = db.execute("SELECT COUNT(*) FROM messages WHERE sender=? AND accepted_at>?",
                                (value["sender"]["agent_id"], timestamp - 3600)).fetchone()[0]
            if hourly >= self.hourly_limit:
                raise BridgeError("rate_limited")
            db.execute("""INSERT INTO messages
                (recipient,message_id,sender,sender_session,recipient_agent,recipient_session,
                 sender_generation,recipient_generation,conversation_id,reply_to,lineage_id,
                 parent_recipient,hop_count,max_hops,state,reason,accepted_at,expires_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    recipient, value["message_id"], value["sender"]["agent_id"],
                    value["sender"]["session_id"], value["recipient"]["agent_id"],
                    value["recipient"]["session_id"], sender_generation, recipient_generation,
                    value["conversation_id"], value["reply_to"],
                    parent["lineage_id"] if parent else value["message_id"],
                    parent["recipient"] if parent else None, value["hop_count"],
                    value["max_hops"], "queued", "mailbox_pending", timestamp,
                    value["expires_at"]))
        return value

    def seal(self, value):
        digest = hashlib.sha256(canonical_json(value)).hexdigest()
        with self.transaction() as db:
            cursor = db.execute("""UPDATE messages SET envelope_digest=?,reason='mailbox_ready'
                WHERE recipient=? AND message_id=? AND state='queued' AND attempted=0
                AND envelope_digest=''""", (
                    digest, identity_key(value["recipient"]), value["message_id"]))
            if cursor.rowcount != 1:
                raise BridgeError("invalid_transition")

    def get(self, message_id):
        uuid_text(message_id, version=4)
        with self.connection() as db:
            if db.execute("SELECT 1 FROM acknowledgements WHERE ack_id=?", (message_id,)).fetchone():
                raise BridgeError("control_message")
            rows = db.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchall()
        if len(rows) != 1:
            raise BridgeError("unknown_or_ambiguous_message")
        return dict(rows[0])

    def begin_attempt(self, message_id):
        # 전송 전에 uncertain을 영속화한다. 이 지점 이후 죽어도 다시 보내지 않는다.
        expired = False
        with self.transaction() as db:
            row = db.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchone()
            if (row is None or row["attempted"] != 0 or row["state"] != "queued" or
                    not row["envelope_digest"]):
                raise BridgeError("already_attempted")
            if parse_utc(row["expires_at"]) <= now_utc():
                db.execute("UPDATE messages SET state='expired',reason='expired' WHERE message_id=?",
                           (message_id,))
                expired = True
            else:
                db.execute("""UPDATE messages SET attempted=1,state='uncertain',reason='dispatch_started'
                    WHERE message_id=?""", (message_id,))
        if expired:
            raise BridgeError("expired")

    def finish_attempt(self, message_id, delivery):
        if delivery.state not in STATES - {"processed"}:
            raise BridgeError("invalid_state")
        with self.transaction() as db:
            cursor = db.execute("""UPDATE messages SET state=?,reason=?
                WHERE message_id=? AND attempted=1 AND state='uncertain'
                AND reason='dispatch_started'""", (delivery.state, delivery.reason, message_id))
            if cursor.rowcount != 1:
                raise BridgeError("invalid_transition")

    def stop_before_delivery(self, message_id, reason):
        with self.transaction() as db:
            db.execute("""UPDATE messages SET state='refused',reason=?
                WHERE message_id=? AND attempted=0 AND state='queued'""", (reason, message_id))

    def expire(self, message_id):
        with self.transaction() as db:
            db.execute("""UPDATE messages SET state='expired',reason='expired'
                WHERE message_id=? AND state<>'processed'""", (message_id,))

    def record_ack(self, message_id, actor):
        """검증된 read만 호출하는 제어 경로. ACK는 우편함이나 어댑터로 보내지 않는다."""
        actor = identity_key(actor)
        with self.transaction() as db:
            rows = db.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchall()
            if len(rows) != 1 or rows[0]["recipient"] != actor:
                raise BridgeError("ack_actor_mismatch")
            row = rows[0]
            if row["state"] not in ("queued", "delivered") or not row["envelope_digest"]:
                raise BridgeError("read_state_blocked")
            if parse_utc(row["expires_at"]) <= now_utc():
                raise BridgeError("expired")
            ack_id = str(uuid.uuid4())
            db.execute("""INSERT INTO acknowledgements
                (ack_id,message_id,recipient,kind,state,created_at) VALUES (?,?,?,'ack','processed',?)""",
                       (ack_id, message_id, actor, iso_utc()))
            db.execute("UPDATE messages SET state='processed',reason='verified_read' WHERE message_id=?",
                       (message_id,))
        return ack_id

    def control_ids(self):
        with self.connection() as db:
            return [row[0] for row in db.execute("SELECT ack_id FROM acknowledgements ORDER BY rowid")]

    def public_status(self, message_id):
        row = self.get(message_id)
        if row["state"] != "processed" and parse_utc(row["expires_at"]) <= now_utc():
            self.expire(message_id)
            row = self.get(message_id)
        # 서명, 본문과 경로는 status에도 포함하지 않는다.
        return {name: row[name] for name in (
            "message_id", "sender", "sender_session", "recipient_agent", "recipient_session",
            "state", "reason", "attempted", "conversation_id", "reply_to", "lineage_id",
            "hop_count", "max_hops", "expires_at")}
