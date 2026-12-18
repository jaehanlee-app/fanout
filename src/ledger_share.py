#!/usr/bin/env python3
"""기기 간 원장(ledger.jsonl) 합본 읽기 — **읽기 전용 집계**, 한 파일 공유는 하지 않는다.

문제: 원장은 기기 로컬(`~/.brain_runs/ledger.jsonl`)이라 mba·mmi 가 따로 쌓는다. 한 파일을 iCloud 로
공유하면 동시 추가 쓰기가 충돌한다. 그래서 **기기마다 자기 파일만 쓴다**:

    export   이 기기의 최근 N일 레코드를 **시간별 요약**(호출자·벤더·모델·노력·오류 여부별 호출수·토큰·$ 합)으로
             `ledger_share/<기기>.jsonl` 로 내보낸다(임시 파일 → 교체, 자기 파일만). 원본은 14일치만 107MB 라 못 싣는다
    paths    합본 읽기 경로 = 이 기기의 살아 있는 원장 + 다른 기기가 내보낸 파일들(자기 기기 파일은 뺀다 — 중복 방지)
    lines    위 경로들의 줄을 차례로 낸다. 요약 행은 읽을 때 **호출 n 줄로 되풀어**(토큰·$ 를 n 등분) 내므로
             소비 스크립트는 `open(ledger_path())` 대신 이것만 바꿔 쓰면 호출수·합계가 그대로 나온다.
             ⚠️ 다른 기기분은 시간 단위·위 5개 키 해상도다 — 호출 단위 분석(재시도·지문 등)은 그 기기에서 직접 본다.

잔량은 합본하지 않는다 — 계정 잔량은 `fanout --quota` 가 벤더에 직접 묻는다(기기 무관).
    python3 src/ledger_share.py export [--days 45]     # 이 기기 → ledger_share/
    python3 src/ledger_share.py status                 # 어떤 기기 파일이 있나
    python3 src/ledger_share.py --self-test
"""
import argparse, datetime, json, os, pathlib, platform, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_DIR = HERE.parent / "ledger_share"


def share_dir() -> pathlib.Path:
    env = os.environ.get("BRAIN_LEDGER_SHARE")
    return pathlib.Path(env).expanduser() if env else DEFAULT_DIR


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in name)


def own_host() -> str:
    return platform.node()


def _ledger_path() -> pathlib.Path:
    sys.path.insert(0, str(HERE))
    import fanout
    return fanout.ledger_path()


def paths(local=None) -> list:
    """살아 있는 이 기기 원장 + 다른 기기 내보내기 파일."""
    out = [pathlib.Path(local) if local else _ledger_path()]
    me = _safe(own_host()) + ".jsonl"
    d = share_dir()
    if d.is_dir():
        out += sorted(p for p in d.glob("*.jsonl") if p.name != me)
    return out


def lines(local=None):
    for p in paths(local):
        try:
            fh = open(p, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for l in fh:
                if '"rollup"' in l:
                    yield from _expand(l)
                else:
                    yield l


def _expand(l):
    try:
        g = json.loads(l)
        n = int(g["n"])
    except (ValueError, KeyError, TypeError):
        return
    tok = g.get("tokens") or {}
    for i in range(n):
        r = {k: v for k, v in g.items() if k not in ("rollup", "n", "tokens", "usd")}
        r["tokens"] = {k: (v // n + (v % n if i == 0 else 0)) for k, v in tok.items()}
        r["usd"] = (g.get("usd") or 0) / n
        yield json.dumps(r, ensure_ascii=False) + "\n"


def export(days=14, local=None, now=None) -> tuple:
    """이 기기 레코드(최근 days 일)를 내보낸다. 반환: (파일, 줄 수)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cut = now - datetime.timedelta(days=days)
    me = own_host()
    d = share_dir()
    d.mkdir(parents=True, exist_ok=True)
    dest = d / (_safe(me) + ".jsonl")
    fd, tmp = tempfile.mkstemp(prefix=".ledger_share.", dir=str(d))
    groups = {}
    try:
        with open(local or _ledger_path(), encoding="utf-8") as r:
            for l in r:
                try:
                    rec = json.loads(l)
                    ts = datetime.datetime.strptime(rec["ts"], "%Y-%m-%dT%H:%M:%S%z")
                except (ValueError, KeyError, TypeError):
                    continue
                if rec.get("host") != me or ts < cut:
                    continue
                key = (rec["ts"][:13] + ":00:00" + rec["ts"][19:], rec.get("caller"), rec.get("vendor"), rec.get("model"),
                       rec.get("effort"), bool(rec.get("error")))
                g = groups.setdefault(key, {"n": 0, "usd": 0.0, "tokens": {}})
                g["n"] += 1
                g["usd"] += rec.get("usd") or 0
                for k, v in (rec.get("tokens") or {}).items():
                    if isinstance(v, (int, float)):
                        g["tokens"][k] = g["tokens"].get(k, 0) + int(v)
        n = 0
        with os.fdopen(fd, "w", encoding="utf-8") as w:
            for (hour, caller, vendor, model, effort, err), g in sorted(groups.items(), key=lambda x: x[0][0]):
                row = {"ts": hour, "host": me, "caller": caller, "vendor": vendor,
                       "model": model, "effort": effort, "rollup": True, "n": g["n"],
                       "usd": round(g["usd"], 8), "tokens": g["tokens"]}
                if err:
                    row["error"] = "요약"
                w.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += g["n"]
        os.chmod(tmp, 0o644)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return dest, n


def self_test() -> int:
    n = 0
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        me = own_host()
        now = datetime.datetime(2026, 11, 1, 12, 0, tzinfo=datetime.timezone.utc)
        led = td / "ledger.jsonl"
        rows = [{"ts": "2026-10-31T10:00:00+0000", "host": me, "usd": 1.0},
                {"ts": "2026-08-01T10:00:00+0000", "host": me, "usd": 9.0},      # 45일 밖
                {"ts": "2026-10-31T11:00:00+0000", "host": "other", "usd": 5.0}]  # 남의 기기 레코드
        led.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n", encoding="utf-8")
        os.environ["BRAIN_LEDGER_SHARE"] = str(td / "share")
        dest, k = export(45, local=led, now=now); n += 1
        assert k == 1 and dest.name == _safe(me) + ".jsonl", (k, dest)
        (td / "share" / "mmi.jsonl").write_text(json.dumps({"ts": "2026-10-31T12:00:00+0000", "host": "mmi", "usd": 2.0}) + "\n")
        ps = paths(led); n += 1
        assert ps == [led, td / "share" / "mmi.jsonl"], ps       # 자기 기기 내보내기 파일은 빠진다
        tot = sum(json.loads(l).get("usd", 0) for l in lines(led) if l.startswith("{") and l.rstrip().endswith("}")
                  and _ok(l)); n += 1
        assert tot == 1.0 + 9.0 + 5.0 + 2.0, tot                  # 살아 있는 원장 전체 + mmi
        assert sum(1 for _ in lines(led)) == 3 + 1 + 1, "행 수(원장 4줄 중 JSON 3 + 깨진 1 + mmi 1)"; n += 1
        g = json.dumps({"ts": "2026-10-31T12:00:00+0000", "host": "mmi", "caller": "c", "vendor": "codex", "rollup": True,
                        "n": 3, "usd": 0.3, "tokens": {"input": 10, "output": 1}})
        ex = [json.loads(x) for x in _expand(g)]
        assert len(ex) == 3 and sum(e["tokens"]["input"] for e in ex) == 10 and abs(sum(e["usd"] for e in ex) - 0.3) < 1e-9; n += 1
        assert not list((td / "share").glob(".ledger_share.*")), "임시 파일이 남았다"; n += 1
        os.environ.pop("BRAIN_LEDGER_SHARE")
    print(f"ledger_share 자체 테스트 통과 ✅ ({n}개 단언)")
    return 0


def _ok(l):
    try:
        json.loads(l)
        return True
    except ValueError:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="기기 간 원장 합본 읽기")
    ap.add_argument("cmd", nargs="?", choices=["export", "status"])
    ap.add_argument("--days", type=int, default=45)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd == "export":
        dest, n = export(a.days)
        print(f"내보냄: {dest} ({n}줄, 최근 {a.days}일, 기기 {own_host()})")
    else:
        for p in paths():
            print(f"{p}  {p.stat().st_size if p.exists() else '없음'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
