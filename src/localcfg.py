"""저장소에 포함하지 않는 로컬 주소 설정을 읽는다."""
import json
import os
from pathlib import Path


def load():
    path = Path(os.environ.get("FANOUT_LOCAL_CONFIG", Path(__file__).resolve().parents[1] / "config/local.json"))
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
