#!/usr/bin/env python3
"""문서가 코드와 어긋나는지 본다. **이 프로젝트가 반복해 밟은 결함이 그것이다.**

`--tools ""`(허용목록인데 제거목록으로 적음) · `readonly`(막는다고 적었는데 안 막음) ·
자기선호 정의(라벨과 값이 다름) · 노력 등가(같은 이름이 다른 자리) ·
`ultra`(노력이 아닌데 칸으로 셈) · 단언 개수(21이라 적힌 곳에 28개) —
**전부 「적힌 것과 실제가 다르다」 한 부류다.**

일회성 점검으로는 또 벌어진다. 그래서 게이트로 둔다.

    python3 scripts/doc_check.py     # 0=통과, 1=불일치

⚠️ **이 검사는 「기기 무관」 주장만 본다.** 경로·CLI 버전·설치 여부는 기기 종속이라
여기서 판정하지 않는다(정본은 `_meta/resources/`). — TOOL_CONTRACT.md 제1 규칙
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import vendors  # noqa: E402
from version import TOOL_VERSION  # noqa: E402


def read(p):
    return (ROOT / p).read_text(errors="ignore")


def main() -> int:
    bad = []

    def need(cond, msg):
        if not cond:
            bad.append(msg)

    ladder = read("VENDOR_LADDER.md")
    contract = read("TOOL_CONTRACT.md")

    # ① 노력 칸 수 — 표의 자릿수가 코드의 사다리와 같아야 한다
    # ⚠️ 표는 자릿수를 `high(3/4)` 로도 `| 3/4 |` 로도 적는다 — **둘 다 인정한다.**
    #    검사기가 표기 형식 하나만 알면 그것이 또 하나의 "라벨과 실제가 다름"이 된다
    #    (260825 실측: 이 검사기의 첫 판은 정확히 그렇게 오탐 2건을 냈다).
    for vendor, rungs in vendors._LADDER.items():
        if "high" not in rungs:
            continue
        slot = f"{rungs.index('high') + 1}/{len(rungs)}"
        need(slot in ladder,
             f"VENDOR_LADDER 에 {vendor} 의 high 자릿수 {slot} 가 없다 (코드는 {len(rungs)}칸)")

    # 낡은 3/6 주장 — **정정 서술 안의 언급은 정상이다.** 그 줄만 뺀다.
    stale = [ln for ln in ladder.splitlines()
             if "3/6" in ln and not any(w in ln for w in ("틀렸다", "정정", "바뀐다", "라 했다"))]
    need(not stale, f"문서에 낡은 3/6 주장이 살아 있다: {stale[:1]}")

    # ② ultra 는 노력이 아니다
    need(vendors.effort_slot("codex", "ultra") is None, "코드가 ultra 를 노력으로 센다")
    need("ultra` 는 노력 값이 아니다" in ladder or "ultra 는 노력 값이 아니다" in ladder,
         "VENDOR_LADDER 에 ultra 정정이 없다")

    # ③ 웹 지원 지도 ↔ 문서  — 🔴 260828 정정: codex 도 웹을 한다(기록 오류였다)
    # 261005 — mimo 는 웹이 **미확인**이라 일부러 끈다(넷의 기록 오류와 다른 경우다)
    need(all(vendors.WEB_SUPPORT.values()), "코드가 아직 웹 불가 벤더를 남겨 뒀다")
    need("codex" in ladder, "가부표에 codex 가 없다")
    # ⚠️ 켤 수 있느냐보다 **끌 수 있느냐**가 반출 규약에 걸린다
    need(vendors.WEB_CANNOT_DISABLE == {"codex"}, "웹 차단 불가 목록이 codex 하나가 아니다")
    need("끌 수 없다" in ladder or "못 끈다" in ladder,
         "VENDOR_LADDER 에 codex 웹 차단 불가가 없다")

    # ④ 턴 상한 — grok 전용이라는 주장
    need(vendors.TURN_SUPPORT["grok"] and not any(
        v for k, v in vendors.TURN_SUPPORT.items() if k != "grok"),
        "TURN_SUPPORT 가 grok 전용이 아니다")
    need("grok` 전용" in contract or "grok 전용" in contract,
         "TOOL_CONTRACT 에 --max-turns 가 grok 전용이라는 서술이 없다")

    # ⑤ 버전 — 코드의 버전이 계약서 최신 이력에 있어야 한다
    need(f"### {TOOL_VERSION}" in contract,
         f"TOOL_CONTRACT 에 현재 버전 {TOOL_VERSION} 의 이력 절이 없다")

    # ⑥ 경로는 조회로만 — 기기 종속 사실을 박지 않는다
    src = read("src/vendors.py")
    need("_find(" in src, "binary() 가 조회를 안 쓴다")

    # ⑦ 신설 문서가 고아가 아닌가 (발견 가능성 — 실제 사용자가 못 찾아 벤더를 오판했다)
    entry = read("AGENTS.md") + read("DOCUMENTATION_MAP.md")
    for doc in ("TOOL_CONTRACT.md", "VENDOR_LADDER.md", "inventory/README.md"):
        need(doc in entry, f"{doc} 가 진입점(AGENTS·DOCUMENTATION_MAP)에서 안 닿는다")

    # ⑧ 측정 주장에 기기 서명이 있는가
    need("측정 기기" in read("inventory/README.md"),
         "inventory 측정에 기기 서명이 없다 — 260817 에 8일간 어느 기기인지 몰랐다")

    # ⑨ 신선도 — **연결됐나만 보면 낡는 것을 못 잡는다** (260827 신설)
    #
    # 이번에 실제로 벌어진 일: `CHANGELOG` 는 매번 갱신했는데 `README` 로드맵이
    # **6일(P8→P12) 동안 멈춰** 있었다. 외부 증거 취합과 버전 체계가 최상위 문서에
    # 한 줄도 없었다. 검사 ①~⑧ 은 전부 통과했다 — **고아는 아닌데 낡았다.**
    #
    # 원인: `AGENTS.md` 완료 게이트가 *"사용자 영향이 바뀌었으면 README 도"* 라는
    # **조건부**라, 매번 "이번 건 아니다"로 넘어간 것이 쌓였다.
    #
    # ⚠️ **우연한 날짜를 주우면 안 된다.** 첫 판은 가격 만료일(2026-11-21)을 집어
    # 엉뚱한 판정을 냈다 — 검사기 자신이 "표기와 실제가 다른" 결함을 가졌던 셈이다.
    # 그래서 **구조적 표지만** 본다: CHANGELOG 의 `## YYYY-MM-DD` 표제와
    # README 로드맵의 `완료 (YYMMDD)` 마커.
    import re as _re

    # ⚠️ CHANGELOG 표제가 **두 형식**이다 — `## 2026-08-21` 과 `## 260827`.
    #    한 형식만 읽으면 검사가 **헛통과한다**(260827 실측: 음성 시험이 안 걸렸다).
    _cl = read("CHANGELOG.md")
    ch_dates = [a[2:] + b + c
                for a, b, c in _re.findall(r"^## (\d{4})-(\d{2})-(\d{2})", _cl, _re.M)]
    ch_dates += _re.findall(r"^## (26\d{4})", _cl, _re.M)
    ch_last = max(ch_dates, default="")
    rd = _re.findall(r"완료 \((\d{6})", read("docs/REFERENCE.md"))
    rd_last = max(rd, default="")
    if ch_last and rd_last:
        need(rd_last >= ch_last,
             f"README 로드맵이 CHANGELOG 보다 낡았다 "
             f"(README 최신 완료 {rd_last} < CHANGELOG {ch_last}) — "
             f"최근 작업이 로드맵·구조도에 빠졌을 수 있다")

    # ⑪ 모델·노력 정본 표가 README 와 어긋나나 (260902 신설)
    #
    # 🔴 **전에는 이름은 `models.json`, 노력은 `vendors.py` 에 갈라져 있었고**
    # 노력 표가 **표시에만** 쓰여 하네스가 지원 안 하는 노력을 그대로 보냈다
    # (agy 3종이 벤더에게 거절당했다). 이제 `models.json` 이 정본인데,
    # **README 표가 낡으면 읽는 사람이 틀린 것을 본다.** 그래서 대조한다.
    import json as _json
    _md = _json.loads((ROOT / "config" / "models.json").read_text(encoding="utf-8"))
    _rm = read("docs/REFERENCE.md")
    _miss, _bad = [], []
    for _v, _e in (_md.get("vendors") or {}).items():
        for _m, _x in (_e.get("models") or {}).items():
            if f"`{_m}`" not in _rm:
                _miss.append(f"{_v}/{_m}")
                continue
            _eff = _x.get("efforts") or []
            # 표의 그 줄을 찾아 노력이 다 적혔는지 본다
            _line = next((ln for ln in _rm.splitlines()
                          if f"**`{_m}`**" in ln and ln.startswith("|")), "")
            if not _line:
                _miss.append(f"{_v}/{_m}(표 밖)")
            elif _x.get("_차단"):
                # ⏸ 차단 모델은 **노력 칸이 「0칸」이 아니라 「미확인」**이다 — 둘을 같은
                #    빈 목록으로 적고 있어 검사가 「없다고 적어라」를 요구했다. 뜻이 다르다.
                #    표는 **못 부른다는 사실**을 적어야 한다(칸 수를 적으면 거짓말이 된다).
                if not any(w in _line for w in ("못 부른다", "미확인", "차단", "존재하지 않는다")):
                    _bad.append(f"{_v}/{_m}(차단인데 표가 그 사실을 안 적음)")
            elif _eff and not all(f"`{r}`" in _line for r in _eff):
                _bad.append(f"{_v}/{_m}")
            elif not _eff and "없다" not in _line:
                _bad.append(f"{_v}/{_m}(0칸인데 표가 그렇게 안 적음)")
    need(not _miss, f"README 정본 표에 빠진 모델: {', '.join(_miss)}")
    need(not _bad, f"README 표의 허용 노력이 config/models.json 과 다르다: {', '.join(_bad)}")

    # ⑫ 날짜 있는 약속이 지났는데 방치됐나 (260902 신설)
    #
    # 설정에 *"이 날짜 이후 값을 바꾼다"* 가 적혀 있는데 **아무것도 강제하지 않았다.**
    # 사람이 기억해 고치는 방식은 이 프로젝트가 반복해 잡아 온 결함의 씨앗이다.
    import subprocess as _sp
    _dl = _sp.run([sys.executable, str(ROOT / "scripts" / "deadlines.py")],
                  capture_output=True, text=True)
    need(_dl.returncode == 0,
         "설정에 **지난 약속**이 있다 — `python3 scripts/deadlines.py` 로 확인하라")

    # ⑬ CHANGELOG 가 계약 이력보다 뒤처졌나 (260903 신설)
    #
    # 🔴 **CHANGELOG 가 260821 에서 멈춘 동안 버전이 2.11.0 까지 올랐다.** 열이틀치가 비었고
    # 아무도 몰랐다. `_meta/LOGGING.md` 는 Code 도메인의 수확 신호로 **CHANGELOG 의 날짜**를
    # 읽으므로, 비면 그날 일한 기록이 볼트에서 사라진다.
    #
    # 검사: `TOOL_CONTRACT.md` 최신 항목의 날짜(YYMMDD) ≤ `CHANGELOG.md` 최신 항목의 날짜.
    # **계약이 바뀐 날은 반드시 서사도 남는다.**
    _cl = read(ROOT / "CHANGELOG.md")
    _tc = read(ROOT / "TOOL_CONTRACT.md")
    _cl_days = _re.findall(r"^## (\d{4})-(\d{2})-(\d{2})", _cl, _re.M)
    _tc_days = _re.findall(r"^### [\d.]+ — (\d{6})", _tc, _re.M)
    if _cl_days and _tc_days:
        _cl_max = max(f"{y[2:]}{m}{d}" for y, m, d in _cl_days)
        _tc_max = max(_tc_days)
        need(_cl_max >= _tc_max,
             f"CHANGELOG 가 계약 이력보다 낡았다 (CHANGELOG {_cl_max} < TOOL_CONTRACT {_tc_max}) "
             f"— 계약이 바뀐 날은 CHANGELOG 에도 남겨라(수확 신호다)")

    # ⑩ 기기 종속 경로가 **코드에** 박혔나 (260827 신설)
    #
    # 어제 `grok` 경로 하드코딩이 brew 설치 기기에서 0.0초에 죽었다. `_find()` 로
    # 고쳤지만 **다시 박혀도 아무도 모른다.** 코드가 지금 깨끗한 것은 우연이 아니라
    # 고쳤기 때문이고, 그것을 지키는 장치가 없었다.
    #
    # ⚠️ **원자료(`findings/raw/`)는 검사하지 않는다** — 그때 그 기기의 기록이라
    # 절대 경로가 박혀 있어야 한다. 고치면 기록을 위조하는 것이다.
    ALLOWED = {
        # vendors.py 의 fallback 은 하드코딩이 아니라 **탐색 순서**다.
        # codex 는 앱 번들 안이라 PATH 에 안 올라온다 — fallback 이 반드시 필요하다.
        "src/vendors.py",
    }
    BAD_PAT = _re.compile(r"[\"'](/Users/|/opt/homebrew/|/Applications/)")
    for rel in ("src", "scripts"):
        for f in sorted((ROOT / rel).rglob("*.py")) + sorted((ROOT / rel).rglob("*.mjs")):
            r = str(f.relative_to(ROOT))
            if r in ALLOWED or "__pycache__" in r:
                continue
            for i, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                st = line.lstrip()
                # ⚠️ 오탐 셋을 뺀다. 첫 판이 make_config 의 **자기 방어 단언**을
                #    "경로를 박았다"로 잡았다 — 검사기 자신이 표기와 실제를 혼동한 것이다.
                if (st.startswith("#")                      # 주석
                        or "⚠️" in line                      # 경고문
                        or st.startswith("assert ")          # 자체 테스트의 방어 단언
                        or "not in" in line):                # 「박히면 안 된다」는 검사
                    continue
                if BAD_PAT.search(line):
                    bad.append(f"{r}:{i} 기기 종속 경로가 코드에 박혔다 — 조회로 바꿔라: "
                               f"{line.strip()[:70]}")

    if bad:
        print(f"문서-코드 불일치 {len(bad)}건 🔴")
        for b in bad:
            print("  ✗", b)
        return 1
    print(f"문서-코드 일치 ✅ (검사 13종 · fanout {TOOL_VERSION})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
