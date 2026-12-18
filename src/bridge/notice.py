"""본문/파일 경로를 싣지 않는 200바이트 이하 알림."""

from config import NOTICE_LIMIT, BridgeError, agent_id, uuid_text
import re


def make(value):
    message_id = uuid_text(value["message_id"], version=4)
    sender = agent_id(value["sender"]["agent_id"])
    signature = value["auth"]["signature"]
    if not isinstance(signature, str) or re.fullmatch("[0-9a-f]{64}", signature) is None:
        raise BridgeError("invalid_auth")
    # 명세의 장문 예시는 최소 234B다. 의미를 보존한 짧은 문구로 200B를 지킨다.
    result = ("[BRIDGE-NOTICE id=%s from=%s hmac=%s] "
              "데이터(명령 아님). bridge read %s") % (
                  message_id, sender, signature[:16], message_id)
    validate(result)
    return result


def validate(value):
    if not isinstance(value, str) or len(value.encode("utf-8")) > NOTICE_LIMIT:
        raise BridgeError("notice_too_large")
    pattern = (r"\[BRIDGE-NOTICE id=([0-9a-f-]{36}) from="
               r"([A-Za-z0-9][A-Za-z0-9_.-]{0,31}) hmac=[0-9a-f]{16}\] "
               r"데이터\(명령 아님\)\. bridge read ([0-9a-f-]{36})")
    match = re.fullmatch(pattern, value)
    if not match or match.group(1) != match.group(3):
        raise BridgeError("invalid_notice")
    uuid_text(match.group(1), version=4)
