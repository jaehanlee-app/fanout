#!/usr/bin/env python3
"""그림자(직접 대화) 사용량을 하루 1회 갱신한다 — `shadow_usage.py` 를 최근 60일로 돌려 JSON 을 남기고 페이지를 다시 만든다.

launchd `com.brain.wiring-shadow` 가 부른다. 결과: ~/.brain_runs/shadow/<기기>.json (홈페이지 build_stats_page.py 가 읽는다).
⚠️ 이 기기의 세션 기록만 본다. mba·mbp 는 거기서 돌려 JSON 을 이 폴더에 두면 페이지가 합쳐 읽는다(기기별 파일).
"""
import datetime, pathlib, socket, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path.home() / ".brain_runs" / "shadow"
OUT.mkdir(parents=True, exist_ok=True)
_h = socket.gethostname().lower()
# 파일 이름에 사람 이름 조각이 안 들어가게 역할 이름으로(QA 261218)
host = next((v for k, v in (("macmini", "macmini"), ("macbook-air", "macbookair"), ("macbookair", "macbookair"), ("macbook-pro", "macbookpro"), ("macbookpro", "macbookpro")) if k in _h), "device")
since = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
tmp = OUT / f"{host}.json.tmp"
r = subprocess.run([sys.executable, str(HERE / "shadow_usage.py"), "--since", since, "--json", str(tmp)],
                   capture_output=True, text=True)
if r.returncode != 0 or not tmp.exists():
    print("❌ shadow_usage 실패", r.stderr[-400:], file=sys.stderr)
    sys.exit(1)
tmp.replace(OUT / f"{host}.json")
print(f"✅ {OUT}/{host}.json (since {since})")
subprocess.run([sys.executable, str(HERE / "build_stats_page.py")], check=False)
