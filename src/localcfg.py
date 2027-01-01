"""저장소에 포함하지 않는 로컬 주소 설정을 읽는다."""
import json
import os
from pathlib import Path


def load():
    # 270101 — 판 폴더는 읽기 전용이라 기기 설정은 판 밖에 둔다: 환경변수 → ~/.config/fanout/local.json → (옛) 판 안 config/local.json
    _home = Path.home() / ".config" / "fanout" / "local.json"
    path = Path(os.environ.get("FANOUT_LOCAL_CONFIG") or (_home if _home.exists() else Path(__file__).resolve().parents[1] / "config/local.json"))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get(key, default=None):
    return load().get(key, default)


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "local.json"
        os.environ["FANOUT_LOCAL_CONFIG"] = str(path)
        assert load() == {}
        path.write_text('{"report_from": "시험"}', encoding="utf-8")
        assert load() == {"report_from": "시험"}
        assert get("report_from") == "시험"
        assert get("없음", "") == ""
        path.write_text("{", encoding="utf-8")
        assert load() == {}
    print("자체 시험 통과")
