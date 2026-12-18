"""기본 거부 허용 목록. 에이전트 쌍을 등록 시점의 세션에도 고정한다."""

from config import (BridgeError, atomic_write, bridge_home, canonical_json,
                    json_lock, read_json_file, uuid_text, agent_id)


class AllowList:
    def __init__(self, home=None):
        self.path = bridge_home(home) / "allow.json"

    def records(self):
        records = read_json_file(self.path)
        if not isinstance(records, dict):
            raise BridgeError("allow_fields")
        for sender, recipients in records.items():
            agent_id(sender)
            if not isinstance(recipients, dict):
                raise BridgeError("allow_fields")
            for recipient, rules in recipients.items():
                agent_id(recipient)
                if not isinstance(rules, list):
                    raise BridgeError("allow_fields")
                for rule in rules:
                    if not isinstance(rule, dict) or set(rule) != {
                            "sender_session", "recipient_session", "kinds"}:
                        raise BridgeError("allow_fields")
                    uuid_text(rule["sender_session"])
                    uuid_text(rule["recipient_session"])
                    if rule["kinds"] != ["data"]:
                        raise BridgeError("data_only")
        return records

    def grant(self, sender, recipient, kinds=("data",)):
        if tuple(kinds) != ("data",):
            raise BridgeError("data_only")
        rule = {"sender_session": sender.session_id,
                "recipient_session": recipient.session_id, "kinds": ["data"]}
        with json_lock(self.path):
            records = self.records()
            rules = records.setdefault(sender.agent_id, {}).setdefault(recipient.agent_id, [])
            if rule not in rules:
                rules.append(rule)
            atomic_write(self.path, canonical_json(records))

    def require(self, sender, recipient, kind="data"):
        for rule in self.records().get(sender.agent_id, {}).get(recipient.agent_id, []):
            if (rule["sender_session"] == sender.session_id and
                    rule["recipient_session"] == recipient.session_id and
                    kind in rule["kinds"]):
                return
        raise BridgeError("not_allowed")
