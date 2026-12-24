#!/usr/bin/env python3
"""모델 화이트리스트를 벤더 실제와 대조한다.

⚠️ **화이트리스트는 낡는다.** 260902 에 `claude-fable-5-1` 이 나왔고, 같은 날
`agy models` 에서 `gemini-3.5-flash` 계열이 **사라졌다.** 목록을 만들어 두고 갱신
경로를 안 만들면 **새 모델을 영구히 막고 없는 모델을 계속 허용한다.**

세 가지를 한다:
  `--list`          벤더 목록 명령이 있는 곳(`agy`)과 우리 표를 대조한다 (호출 0회)
  `--probe V M`     이름 하나가 실제로 도는지 **한 번 불러** 본다
  (기본)            표 자체의 온전성만 본다 (호출 0회)
"""
import argparse
import json
import os
import pathlib
import subprocess
import tempfile
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import fanout  # noqa: E402
import vendors  # noqa: E402


def load() -> dict:
    return json.loads(fanout.MODELS_PATH.read_text(encoding="utf-8"))


def check_shape(d: dict) -> int:
    bad = 0
    for v in vendors.VENDORS:
        e = (d.get("vendors") or {}).get(v)
        if not e or not e.get("models"):
            print(f"  🔴 {v}: 표에 모델이 없다"); bad += 1; continue
        if not e.get("_확인일"):
            print(f"  🔴 {v}: `_확인일` 이 없다 — 언제 확인한 목록인지 모른다"); bad += 1
        print(f"  {'✅' if e.get('_확인일') else '🔴'} {v:7s} {len(e['models'])}개 "
              f"(확인 {e.get('_확인일','?')} · {e.get('_확인법','?')})")
    return bad


MIMO_NON_CHAT = ("-asr", "-tts")      # 음성 인식·합성 — 글 묻고 답하는 하네스 대상이 아니다


def parse_mimo_models(payload: dict) -> tuple[set, set]:
    """`/v1/models` 응답 → (대화 모델, 대상 아닌 모델)."""
    ids = {m.get("id") for m in (payload.get("data") or []) if m.get("id")}
    other = {i for i in ids if any(t in i for t in MIMO_NON_CHAT)}
    return ids - other, other


def cross_check_mimo(d: dict) -> int:
    """⭐ 261005 — **MiMo 에는 정본 목록이 있다**(`/v1/models`, 키로 조회 · 호출 0회). agy 다음 둘째다."""
    import urllib.request
    key = os.environ.get("MIMO_API_KEY")
    if not key:
        print("  ℹ️ mimo: MIMO_API_KEY 가 없어 목록 대조를 건너뛴다(이 기기에 키가 없다)")
        return 0
    base = os.environ.get("MIMO_BASE_URL", vendors.MIMO_BASE_URL_DEFAULT).rsplit("/anthropic", 1)[0]
    try:
        req = urllib.request.Request(base + "/v1/models", headers={"Authorization": f"Bearer {key}"})
        payload = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    except Exception as e:
        print(f"  ⚠️ mimo 목록을 못 불렀다({type(e).__name__}) — 「사라졌다」가 아니라 「못 물어봤다」. 대조를 건너뛴다.")
        return 0
    live, other = parse_mimo_models(payload)
    ours = {k for k, v in ((d["vendors"].get("mimo") or {}).get("models") or {}).items()
            if not (isinstance(v, dict) and v.get("_차단"))}     # 261106 — 차단 표시한 칸은 「사라졌다」로 다시 세지 않는다(agy 와 같은 규칙)
    gone, new = sorted(ours - live), sorted(live - ours)
    print(f"\n  mimo 정본 {len(live)}종(대화) · 우리 표 {len(ours)}종 · 대상 아님 {len(other)}종(음성)")
    if gone:
        print(f"  🔴 **벤더에서 사라졌다**: {', '.join(gone)} — 표에서 빼라")
    if new:
        print(f"  🟡 **벤더에 새로 있다**: {', '.join(new)} — 쓸 것이면 표에 넣어라")
    if not gone and not new:
        print("  ✅ 일치")
    return len(gone)


def cross_check_agy(d: dict) -> int:
    """⭐ `agy` 만 정본 목록 명령이 있다 — 유일하게 기계로 대조된다."""
    try:
        out = subprocess.run([vendors.binary("agy"), "models"], capture_output=True,
                             text=True, timeout=120, stdin=subprocess.DEVNULL).stdout
    except Exception as e:
        print(f"  ⚠️ agy models 를 못 불렀다: {e}"); return 0
    raw = set()
    for line in out.splitlines():
        name = line.split()[0] if line.split() else ""
        if name and " " not in name and name != "Fetching":
            raw.add(name)

    # ⚠️ **접미가 노력인지 이름의 일부인지 구별이 안 된다.**
    # 260902 첫 실행에서 걸렸다 — `gpt-oss-120b-medium` 은 `-high`·`-low` 짝이 **없다.**
    # 즉 `medium` 이 이름의 일부다. 반면 `gemini-3.7-flash-{high,medium,low}` 는 셋이 다 있다.
    # **규칙: 같은 밑동에 접미가 둘 이상 붙어 나타날 때만 노력으로 본다.**
    SUF = ("-high", "-medium", "-low")
    stems = {}
    for n in raw:
        for suf in SUF:
            if n.endswith(suf):
                stems.setdefault(n[: -len(suf)], set()).add(suf)
                break
    live = set()
    for n in raw:
        base = next((n[: -len(s2)] for s2 in SUF if n.endswith(s2)), None)
        live.add(base if base and len(stems.get(base, ())) > 1 else n)
    # 🔴 260902 — **조회 실패를 「벤더에서 사라졌다」로 보고하고 있었다.**
    # 콜드스타트의 `codex` 가 샌드박스 안에서 `agy models` 를 못 불러 빈 목록을 받았고,
    # 우리 도구가 *"agy 모델 6개가 벤더 목록에서 사라졌다"* 고 **거짓 경보**를 냈다.
    # **「물어봤는데 없다」와 「못 물어봤다」는 다르다.**
    if not live:
        print("  ⚠️ **`agy models` 에서 모델 이름을 하나도 못 읽었다** — "
              "「사라졌다」가 아니라 **「못 물어봤다」**이다(샌드박스·네트워크·형식 변경). "
              "대조를 건너뛴다.")
        return 0

    _tbl = (d["vendors"]["agy"] or {}).get("models") or {}
    # 261014 — `_차단` 으로 이미 표시한 이름(사라짐·구독 밖)은 「알고 있는 부재」다. 다시 경보하지 않는다.
    blocked = {m for m, v in _tbl.items() if isinstance(v, dict) and v.get("_차단")}
    ours = set(_tbl) - blocked
    gone, new = sorted(ours - live), sorted(live - ours - blocked)
    print(f"\n  agy 정본 {len(live)}종 · 우리 표 {len(ours)}종(차단 표시 {len(blocked)}종 제외: {', '.join(sorted(blocked)) or '-'})")
    if gone:
        print(f"  🔴 **벤더에서 사라졌다**: {', '.join(gone)} — 표에서 빼라")
    if new:
        print(f"  🟡 **벤더에 새로 있다**: {', '.join(new)} — 쓸 것이면 표에 넣어라")
    if not gone and not new:
        print("  ✅ 일치")
    return len(gone)


def probe(vendor: str, model: str) -> int:
    """이름 하나를 **실제로 불러** 본다. ⚠️ 호출 1회를 쓴다."""
    print(f"  ⚠️ {vendor} 에 {model!r} 로 실호출 1회를 쓴다…")
    # 🔴 **260910 — 이 함수가 고장나 있었다.** 화이트리스트에 없는 이름을 부르면 하네스가
    # **호출 전에 거절**하고, 그 거절은 `p.error` 라 **stderr** 로 간다. 판정은 stdout 만 봤고
    # 산출 파일도 안 생기므로 결과가 늘 `🔴 안 된다 — 응답: ''` 였다.
    # **즉 「새 모델이 되는지 확인하는 도구」가 새 모델을 전부 안 된다고 답했다** —
    # 오늘 `claude-opus-4-8`(실재·정상 응답)과 `gpt-6-astra`(당시 CLI 문제)를 둘 다 오판했다.
    # 고침 둘: ① `--allow-unlisted-model` 로 우리 문턱을 넘는다 ② **우리 거절과 벤더 거절을 가른다.**
    out_dir = tempfile.mkdtemp(prefix="probe_")
    r = subprocess.run(
        [sys.executable, str(HERE.parent / "src" / "fanout.py"), "--vendor", vendor,
         "--model", model, "-p", "1+1 은? 숫자만.", "--no-verify",
         "--allow-unlisted-model", "--no-ladder", "모델 확인(models_check)", "--caller", "<주소>", "--out", out_dir],
        capture_output=True, text=True, timeout=600)
    txt = pathlib.Path(out_dir, f"{vendor}.txt")
    body = txt.read_text(encoding="utf-8", errors="replace")[:200] if txt.exists() else ""
    both = (r.stdout or "") + (r.stderr or "")
    if any(k in both for k in ("모르는 모델", "못 부른다", "unrecognized arguments")):
        # 우리가 막은 것을 「벤더가 안 된다」로 적지 않는다 — 그 혼동이 이 버그의 정체였다.
        print(f"  ⚠️ **우리 하네스가 막았다**(벤더 판정 아님) — {both.strip().splitlines()[-1][:160]}")
        return 1
    ok = bool(body.strip()) and "실패" not in r.stdout
    print(f"  {'🟢 돈다' if ok else '🔴 벤더가 거절했다'} — 응답: {body.strip()[:120]!r}")
    if not ok:
        _tail = [ln for ln in both.splitlines() if ln.strip()][-3:]
        for ln in _tail:
            print(f"     {ln[:160]}")
    if ok:
        print(f"  → `config/models.json` 의 {vendor}.models 에 {model!r} 를 넣고 `_확인일` 을 고쳐라")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="모델 화이트리스트 대조")
    ap.add_argument("--list", action="store_true", help="(260924 부터 기본으로 돈다 — 호환용) 벤더 목록 명령과 대조(호출 0회)")
    ap.add_argument("--probe", nargs=2, metavar=("벤더", "모델"), help="이름 하나를 실호출로 확인")
    a = ap.parse_args()
    d = load()
    if a.probe:
        return probe(*a.probe)
    print(f"화이트리스트: {fanout.MODELS_PATH}")
    bad = check_shape(d)
    # 🔴 260924 — **대조기가 있는데 기본 실행에서 안 돌았다.** `--list` 를 줘야만 `agy models` 와
    # 대조했고, 매일 도는 게이트는 인자 없이 불러 **모양만 보고 ✅** 를 냈다. 그래서
    # `gemini-3.8-flash`(260902 출시)가 벤더 목록에 **22일** 떠 있는데 아무도 몰랐다.
    # 호출 0회라 비용이 없다 — **기본으로 돈다.** `--list` 는 호환을 위해 남긴다.
    bad += cross_check_agy(d)
    bad += cross_check_mimo(d)
    print()
    print("⚠️ **목록 명령이 있는 벤더는 `agy`·`mimo` 둘이다** — 나머지 셋은 실호출로만 확인된다.")
    print("⚠️ 화이트리스트는 낡는다. 새 모델을 만나면 막지 말고 `--probe` 로 확인해 등재하라.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
