#!/usr/bin/env python3
"""격리 브라우저 MCP 서버 — 사람 Chrome 대신 호출별 임시 프로필을 준다.

브라우저 조작은 agent_web.mjs 에 모은다. 서버는 인자를 전달하고 종료 때
프로필을 지워 쿠키·입력값이 다음 에이전트에 남지 않게 한다.
"""
from __future__ import annotations

import atexit
import base64
import os
import re
import json
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "browser" / "agent_web.mjs"
COMMANDS = {
    "browser_open": ("open", ["url"], "격리 브라우저에서 공개 웹 URL 을 연다."),
    "browser_links": ("links", [], "현재 페이지의 링크를 최대 200개 읽는다."),
    "browser_click": ("click", ["target"], "CSS 선택자 또는 text=문구 로 클릭한다."),
    "browser_fill": ("fill", ["selector", "value"], "CSS 선택자의 입력란에 값을 채운다."),
    "browser_screenshot": ("screenshot", ["name"], "서버 전용 출력 폴더에 새 PNG 화면을 저장하고 경로를 돌려준다."),
}
TOOLS = [{"name": name, "description": description, "inputSchema": {
    "type": "object", "properties": {key: {"type": "string"} for key in keys},
    "required": keys, "additionalProperties": False,
}} for name, (_, keys, description) in COMMANDS.items()]


def node_path() -> str:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("node 실행 파일을 PATH 에서 찾을 수 없다")
    return node


class ScreenshotStore:
    """프로필 밖 디렉터리 FD 를 고정한다. 경로 교체와 기존 파일 덮어쓰기를 거절한다."""
    def __init__(self):
        self.path = pathlib.Path(tempfile.mkdtemp(prefix="brain_agent_screenshots_")).resolve()
        self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def save(self, name: str, encoded: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.png", name):
            raise ValueError("스크린샷은 단일 .png 파일 이름이어야 한다")
        data = base64.b64decode(encoded, validate=True)
        # 쓰기 직전 realpath 와 inode 를 재확인한다. 이후 교체돼도 openat 은 고정 FD 안에만 쓴다.
        if self.path.resolve(strict=True) != self.path or self.path.is_symlink():
            raise ValueError("스크린샷 출력 폴더가 바뀌었다")
        expected, actual = os.fstat(self.fd), self.path.stat()
        if (expected.st_dev, expected.st_ino) != (actual.st_dev, actual.st_ino):
            raise ValueError("스크린샷 출력 폴더가 바뀌었다")
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self.fd)
        with os.fdopen(fd, "wb") as output:
            output.write(data)
        return str(self.path / name)

    def close(self):
        os.close(self.fd)
        shutil.rmtree(self.path, ignore_errors=True)


def call_tool(name: str, arguments: dict, profile: str, screenshots: ScreenshotStore | None = None) -> dict:
    try:
        if name not in COMMANDS:
            raise ValueError("알 수 없는 브라우저 도구다")
        command, keys, _ = COMMANDS[name]
        if not isinstance(arguments, dict) or set(arguments) != set(keys):
            raise ValueError("도구 인자가 스키마와 다르다")
        if any(not isinstance(arguments[key], str) for key in keys):
            raise ValueError("도구 인자는 문자열이어야 한다")
        if command == "screenshot" and (screenshots is None or
                not re.fullmatch(r"[A-Za-z0-9_-]+\.png", arguments["name"])):
            raise ValueError("서버 출력 폴더와 단일 .png 파일 이름이 필요하다")
        proc = subprocess.run(
            [node_path(), str(SCRIPT), "--profile-dir", profile, command,
             *(arguments[key] for key in keys)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90,
            # 브라우저 자식은 벤더 인증 키도 필요 없다.
            env={key: value for key, value in os.environ.items()
                 if key in {"PATH", "HOME", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL"}})
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="", flush=True)
        result = json.loads(proc.stdout)
        if proc.returncode or isinstance(result, dict) and result.get("ok") is False:
            message = result.get("error", "브라우저 명령 실패") if isinstance(result, dict) else "브라우저 명령 실패"
            raise ValueError(message)
        if command == "screenshot":
            result = {"ok": True, "path": screenshots.save(arguments["name"], result["png_base64"])}
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
    except Exception as exc:
        message = "브라우저 호출 제한 90초를 넘었다" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        return {"isError": True, "content": [{"type": "text", "text": message}]}


def send(message: dict) -> None:
    print(json.dumps(message, ensure_ascii=False), flush=True)


def main() -> int:
    profile = tempfile.mkdtemp(prefix="brain_agent_browser_")
    atexit.register(shutil.rmtree, profile, ignore_errors=True)
    screenshots = ScreenshotStore()
    # SIGTERM 도 정리 경로로 보낸다. SIGKILL 은 운영체제상 처리할 수 없다.
    def stop(_signum, _frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    try:
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON 해석 실패"}})
                continue
            if not isinstance(msg, dict):
                send({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "잘못된 요청"}})
                continue
            if "id" not in msg:
                continue
            rid, method = msg["id"], msg.get("method")
            params = msg.get("params") or {}
            if not isinstance(params, dict):
                send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "잘못된 인자"}})
                continue
            if method == "initialize":
                result = {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                          "capabilities": {"tools": {}},
                          "serverInfo": {"name": "brain_browser", "version": "1.0.0"}}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                result = call_tool(params.get("name", ""), params.get("arguments", {}), profile, screenshots)
            elif method == "ping":
                result = {}
            else:
                send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "미지원 메서드"}})
                continue
            send({"jsonrpc": "2.0", "id": rid, "result": result})
    finally:
        screenshots.close()
        shutil.rmtree(profile, ignore_errors=True)
    return 0


def self_test() -> int:
    """URL·경로 검사는 실제 JS 로직으로, 서버 배선은 가짜 프로세스로 확인한다."""
    proc = subprocess.run([node_path(), str(SCRIPT), "--self-test"],
                          capture_output=True, text=True, timeout=90)
    if proc.returncode:
        raise AssertionError(proc.stdout + proc.stderr)
    assert json.loads(proc.stdout)["ok"] is True
    print(json.loads(proc.stdout)["message"])
    with tempfile.TemporaryDirectory() as outside_dir, mock.patch(__name__ + ".subprocess.run") as run:
        run.return_value = subprocess.CompletedProcess([], 0, '{"ok":true,"png_base64":"aW1hZ2U="}', "")
        screenshots = ScreenshotStore()
        for name, (command, keys, _) in COMMANDS.items():
            args = {key: "shot.png" if key == "name" else "시험값" for key in keys}
            assert not call_tool(name, args, "/임시프로필", screenshots).get("isError")
            invocation = run.call_args
            assert invocation.args[0][2:] == ["--profile-dir", "/임시프로필", command, *args.values()]
            assert invocation.kwargs["timeout"] == 90
        assert (screenshots.path / "shot.png").read_bytes() == b"image"
        assert call_tool("browser_screenshot", {"name": "shot.png"}, "/임시프로필", screenshots)["isError"]
        outside = pathlib.Path(outside_dir) / "outside.png"
        (screenshots.path / "link.png").symlink_to(outside)
        assert call_tool("browser_screenshot", {"name": "link.png"}, "/임시프로필", screenshots)["isError"]
        assert not outside.exists()
        assert call_tool("browser_screenshot", {"name": "../escape.png"}, "/임시프로필", screenshots)["isError"]
        original = screenshots.path
        moved = original.with_name(original.name + "_moved")
        original.rename(moved)
        original.symlink_to(outside_dir, target_is_directory=True)
        assert call_tool("browser_screenshot", {"name": "race.png"}, "/임시프로필", screenshots)["isError"]
        assert not (pathlib.Path(outside_dir) / "race.png").exists()
        original.unlink()
        moved.rename(original)
        screenshots.close()
        before = run.call_count
        assert call_tool("browser_open", {}, "/임시프로필")["isError"]
        assert call_tool("없음", {}, "/임시프로필")["isError"]
        assert run.call_count == before
        run.side_effect = subprocess.TimeoutExpired("node", 90)
        assert call_tool("browser_links", {}, "/임시프로필")["isError"]
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "browser_open", "arguments": {"url": "http://127.0.0.1"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "ping"},
    ]
    proc = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve())],
                          input="".join(json.dumps(msg) + "\n" for msg in messages),
                          capture_output=True, text=True, timeout=90)
    assert proc.returncode == 0, proc.stderr
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [reply["id"] for reply in replies] == [1, 2, 3, 4]
    assert {tool["name"] for tool in replies[1]["result"]["tools"]} == {
        "browser_open", "browser_links", "browser_click", "browser_fill", "browser_screenshot"}
    assert replies[2]["result"]["isError"] is True
    assert "로컬·사설망" in replies[2]["result"]["content"][0]["text"]
    assert replies[3]["result"] == {}
    print("browser_server 자체 시험 통과 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(self_test() if sys.argv[1:] == ["--self-test"] else main())
