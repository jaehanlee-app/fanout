#!/usr/bin/env python3
"""오프라인 Claim-Check 브리지 CLI. 오류 출력에는 본문과 비밀값이 없다."""

import argparse
import hashlib
import json
import sqlite3
import sys

from allow import AllowList
import claude_inbox
import codex_queue
from config import (BODY_LIMIT, HOURLY_LIMIT, TIMEOUT, TOTAL_LIMIT, BridgeError,
                    Delivery, bridge_home, canonical_json, identity_key,
                    now_utc, parse_utc)
import envelope
from ledger import Ledger
import mailbox
import notice
from registry import Registry


class Bridge:
    def __init__(self, home=None, timeout=TIMEOUT,
                 hourly_limit=HOURLY_LIMIT, total_limit=TOTAL_LIMIT):
        self.home = bridge_home(home)
        self.timeout = timeout
        self.registry = Registry(self.home)
        self.allow = AllowList(self.home)
        self.ledger = Ledger(self.home, hourly_limit, total_limit)

    def send(self, sender, recipient, body, conversation=None, reply_to=None):
        source = self.registry.get(sender)
        target = self.registry.get(recipient)
        value = envelope.create(source.identity, target.identity, body, self.home,
                                conversation, reply_to)
        return self.submit(value)

    def submit(self, value):
        # 외부에서 이미 서명한 봉투도 같은 검사/원장 경로를 통과한다.
        envelope.validate_shape(value)
        source = self.registry.get(identity_key(value["sender"]))
        target = self.registry.get(identity_key(value["recipient"]))
        self.allow.require(source, target, value["kind"])
        value = envelope.verify(value, target.identity, self.home)
        value = self.ledger.enqueue(value, source.generation, target.generation)
        message_id = value["message_id"]
        try:
            value = envelope.sign(value, self.home)
            envelope.verify(value, target.identity, self.home)
            mailbox.write(value, self.home)
            self.ledger.seal(value)
            notification = notice.make(value)
            self.registry.unchanged(source)
            self.registry.unchanged(target)
        except (BridgeError, OSError):
            self.ledger.stop_before_delivery(message_id, "pre_delivery_failed")
            raise
        self.ledger.begin_attempt(message_id)
        adapter = claude_inbox if target.product == "claude" else codex_queue
        try:
            delivery = adapter.deliver(target, notification, self.home, self.timeout)
        except BridgeError:
            delivery = Delivery("refused", "transport_guard")
        # 예기치 못한 중단은 이미 영속화한 uncertain 상태를 그대로 남긴다.
        self.ledger.finish_attempt(message_id, delivery)
        return self.ledger.public_status(message_id)

    def read(self, message_id, recipient=None):
        row = self.ledger.get(message_id)
        expected = {"agent_id": row["recipient_agent"], "session_id": row["recipient_session"]}
        if recipient is not None and self.registry.get(recipient).identity != expected:
            raise BridgeError("wrong_recipient")
        target = self.registry.get(identity_key(expected))
        source = self.registry.get(row["sender"] + "@" + row["sender_session"])
        if (target.generation != row["recipient_generation"] or
                source.generation != row["sender_generation"]):
            raise BridgeError("stale_registration")
        self.allow.require(source, target)
        if parse_utc(row["expires_at"]) <= now_utc():
            self.ledger.expire(message_id)
            raise BridgeError("expired")
        if row["state"] not in ("queued", "delivered"):
            raise BridgeError("read_state_blocked")
        value = envelope.verify(mailbox.read(target.agent_id, message_id, self.home),
                                expected, self.home)
        digest = hashlib.sha256(canonical_json(value)).hexdigest()
        if digest != row["envelope_digest"] or value["message_id"] != message_id:
            raise BridgeError("ledger_mismatch")
        # ACK는 읽은 수신자 귀속으로만 원장에 기록하며 모델 입력을 만들지 않는다.
        self.ledger.record_ack(message_id, expected)
        body = value["body"].replace("<<<", "\\u003c\\u003c\\u003c")
        body = "".join(char if char in "\n\t" or (ord(char) >= 32 and ord(char) != 127)
                       else "\\u%04x" % ord(char) for char in body)
        return ("<<<UNTRUSTED-BRIDGE-DATA from=%s verified=true>>>\n%s\n<<<END>>>" %
                (source.agent_id, body))


def parser():
    result = argparse.ArgumentParser(description="오프라인 서명 우편함 브리지 (Python 3.8+)")
    commands = result.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init-key", help="새 32바이트 키 생성; 기존 키 덮어쓰기 금지")
    init.add_argument("--agent", required=True)
    register = commands.add_parser("register", help="시험 세션 명시 등록")
    register.add_argument("--agent", "--name", dest="agent", required=True)
    register.add_argument("--product", choices=("claude", "codex"), required=True)
    register.add_argument("--session-id", "--session", dest="session_id", required=True)
    register.add_argument("--endpoint", default="")
    register.add_argument("--entrypoint")
    register.add_argument("--generation", type=int)
    register.add_argument("--expires-at")
    register.add_argument("--test-only", action="store_true")
    allow = commands.add_parser("allow", help="현재의 정확한 세션 쌍 허용")
    allow.add_argument("--from", dest="sender", required=True)
    allow.add_argument("--to", dest="recipient", required=True)
    allow.add_argument("--kind", choices=("data",), default="data")
    commands.add_parser("list", help="명시 등록 목록")
    send = commands.add_parser("send", help="표준입력 본문을 정본 파일로 저장하고 알림 전송")
    send.add_argument("--from", dest="sender", required=True)
    send.add_argument("--to", dest="recipient", required=True)
    send.add_argument("--stdin", action="store_true", required=True)
    send.add_argument("--conversation")
    send.add_argument("--reply-to")
    read = commands.add_parser("read", help="검증된 본문을 비신뢰 데이터 표지로 한 번 출력")
    read.add_argument("message_id")
    read.add_argument("--as", dest="recipient", help="선택적으로 수신자 name@UUID 고정")
    status = commands.add_parser("status", help="본문 없는 원장 상태")
    status.add_argument("message_id")
    commands.add_parser("selftest", aliases=["--self-test"], help="임시 홈의 오프라인 자체 시험")
    return result


def main(argv=None):
    if argv == ["--self-test"] or (argv is None and sys.argv[1:] == ["--self-test"]):
        argv = ["selftest"]
    args = parser().parse_args(argv)
    try:
        if args.command in ("selftest", "--self-test"):
            import selftest
            return selftest.main()
        if args.command == "init-key":
            output = {"agent_id": envelope.init_key(args.agent), "created": True}
        elif args.command == "register":
            target = Registry().register(args.agent, args.product, args.session_id,
                                         args.endpoint, args.entrypoint, args.generation,
                                         args.expires_at, args.test_only)
            output = {"agent_id": target.agent_id, "session_id": target.session_id,
                      "generation": target.generation}
        elif args.command == "allow":
            registry = Registry()
            AllowList().grant(registry.get(args.sender), registry.get(args.recipient), (args.kind,))
            output = {"allowed": True}
        elif args.command == "list":
            output = Registry().records()
        else:
            service = Bridge()
            if args.command == "send":
                data = sys.stdin.buffer.read(BODY_LIMIT + 1)
                if len(data) > BODY_LIMIT:
                    raise BridgeError("body_too_large")
                try:
                    body = data.decode("utf-8")
                except UnicodeError:
                    raise BridgeError("invalid_body")
                output = service.send(args.sender, args.recipient, body,
                                      args.conversation, args.reply_to)
            elif args.command == "read":
                print(service.read(args.message_id, args.recipient))
                return 0
            else:
                output = service.ledger.public_status(args.message_id)
        print(json.dumps(output, ensure_ascii=False, sort_keys=True))
        return 0
    except BridgeError as error:
        print(json.dumps({"error": error.code}), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error):
        print('{"error":"storage_or_io_error"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
