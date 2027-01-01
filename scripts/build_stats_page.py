#!/usr/bin/env python3
"""fanout 사용량·비용 요약 페이지를 만든다 — 대장(ledger.jsonl)에서 **스크립트로** 뽑는다(손으로 옮기지 않는다).

실행:  python3 scripts/build_stats_page.py [--file 대장.jsonl ...] [--days 60]
출력:  _meta/site/@proj_multivendor-wiring/stats.html (한 파일 HTML · 외부 자원 없음) + index.md
⚠️ 금액은 벤더보고($)와 추정($, 토큰×단가)이 섞여 있다 — 출처별로 갈라 보인다. 「쓴 양」이지 「남은 양」이 아니다.
⚠️ 하네스를 지난 호출만 잡힌다. 이 기기의 대장만 읽는다(기본).
"""
import sys
import re, argparse, collections, datetime, html, json, pathlib

VAULT = pathlib.Path(__file__).resolve().parents[3]
OUT = VAULT / "_meta/site/@proj_multivendor-wiring"
COLORS = {"codex": "#2563eb", "claude": "#d97706", "grok": "#6b7280", "agy": "#059669", "mimo": "#9333ea"}


def _proj():
    """프로젝트 폴더(reports/·문서가 사는 곳). 코드는 판 폴더(읽기 전용)에서 돌므로 산출물은 여기로 쓴다 — FANOUT_PROJECT 로 바꿀 수 있다."""
    import os
    p = pathlib.Path(os.environ.get("FANOUT_PROJECT") or pathlib.Path.home() / "Brain" / "Code" / "d260817_multivendor_cli_wiring")
    return p if p.is_dir() else pathlib.Path(__file__).resolve().parent.parent

def load(paths):
    for p in paths:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                yield json.loads(line)
            except Exception:
                yield {"_broken": True}


def host_label(h):
    """기기 이름에서 사람 이름 조각을 빼고 역할 이름으로 바꾼다(QA 261218)."""
    low = (h or "").lower()
    for k, v in (("macmini", "맥미니"), ("macbook-air", "맥북에어"), ("macbookair", "맥북에어"), ("macbook-pro", "맥북프로"), ("macbookpro", "맥북프로")):
        if k in low:
            return v
    return "기기"


def esc(x):
    return html.escape(str(x))


def table(head, rows, right=()):
    h = "".join(f"<th>{esc(c)}</th>" for c in head)
    b = ""
    for r in rows:
        b += "<tr>" + "".join(f'<td{" class=r" if i in right else ""}>{esc(c)}</td>' for i, c in enumerate(r)) + "</tr>"
    return f'<div class="sc"><table><tr>{h}</tr>{b}</table></div>'


def stacked(days, series, vendors, w=640, h=260):
    """일별 누적 막대. $ 눈금은 스크롤 상자 밖 왼쪽에 고정하고, 막대만 가로로 민다(QA r55)."""
    mx = max([sum(series[d].get(v, 0) for v in vendors) for d in days] + [1e-9])
    aw, mb, mt = 56, 36, 10
    pw, ph = w - aw - 10, h - mb - mt
    bw = pw / max(len(days), 1)
    axis = [f'<svg width="{aw}" height="{h}" viewBox="0 0 {aw} {h}" style="flex:none" role="img" aria-label="비용 눈금">']
    plot = [f'<svg viewBox="0 0 {pw+10} {h}" preserveAspectRatio="none" style="width:100%;min-width:{pw+10}px;height:{h}px;display:block" role="img" aria-label="일별 추정 비용 누적 막대">']
    for i in range(5):
        y = mt + ph - ph * i / 4
        plot.append(f'<line x1="0" x2="{pw+10}" y1="{y:.1f}" y2="{y:.1f}" stroke="#ddd"/>')
        axis.append(f'<text x="{aw-6}" y="{y+4:.1f}" font-size="13" text-anchor="end" fill="#555">${mx*i/4:,.0f}</text>')
    for k, d in enumerate(days):
        y0 = mt + ph
        for v in vendors:
            val = series[d].get(v, 0)
            if val <= 0:
                continue
            hh = ph * val / mx
            y0 -= hh
            plot.append(f'<rect x="{k*bw+1:.1f}" y="{y0:.1f}" width="{max(bw-2,1):.1f}" height="{hh:.1f}" fill="{COLORS.get(v,"#999")}">'
                        f'<title>{d} {v} ${val:,.2f}</title></rect>')
        if k % max(len(days) // 8, 1) == 0:
            plot.append(f'<text x="{k*bw+bw/2:.1f}" y="{h-14}" font-size="13" text-anchor="middle" fill="#555">{d[5:]}</text>')
    axis.append("</svg>")
    plot.append("</svg>")
    leg = " ".join(f'<span><i style="background:{COLORS.get(v,"#999")}"></i>{v}</span>' for v in vendors)
    return ('<div style="display:flex">' + "".join(axis) + '<div class="sc chart" style="flex:1;min-width:0">' + "".join(plot) + '</div></div>'
            + f'<div class="leg">{leg}</div><p class="hint">← 가로로 밀면 이전 날짜 (최근 날짜가 먼저 보인다) · $ 눈금은 왼쪽에 고정</p>')


def preview(days, daily, dcalls, vendors, out_path, sh=None):
    """공간 첫 화면용 그림 한 장(PNG) — 숫자 3칸 + 일별 비용 막대. PIL 이 없으면 건너뛴다."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        print("⚠️ PIL 없음 — 미리보기 그림 건너뜀")
        return
    def font(sz):
        for f in ("/System/Library/Fonts/AppleSDGothicNeo.ttc", "/System/Library/Fonts/Supplemental/AppleGothic.ttf"):
            try:
                return ImageFont.truetype(f, sz)
            except Exception:
                pass
        return ImageFont.load_default()
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    tot_calls = sum(dcalls[x] for x in days)
    tot_usd = sum(sum(daily[x].values()) for x in days)
    last = days[-1]
    tiles = [(f"최근 {len(days)}일 호출", f"{tot_calls:,}"), (f"최근 {len(days)}일 추정 $", f"${tot_usd:,.0f}"), (f"오늘({last[5:]})", f"{dcalls[last]:,}건 · ${sum(daily[last].values()):,.0f}")]
    d.text((40, 24), "fanout 사용량·비용 (배선팀)", font=font(34), fill="#111")
    if sh:
        d.text((W - 40, 30), f"fanout 대장 ${tot_usd:,.0f} · 직접 대화(그림자) 추정 ${sh:,.0f} — 따로 셈", font=font(24), fill="#b45309", anchor="ra")
    for i, (lab, val) in enumerate(tiles):
        x = 40 + i * 380
        d.rounded_rectangle((x, 84, x + 350, 214), 12, fill="#f3f4f6")
        d.text((x + 18, 96), lab, font=font(24), fill="#555")
        d.text((x + 18, 134), val, font=font(46), fill="#111")
    ml, mt, pw, ph = 100, 250, W - 140, 290
    mx = max([sum(daily[x].values()) for x in days] + [1e-9])
    for i in range(5):
        y = mt + ph - ph * i / 4
        d.line((ml, y, ml + pw, y), fill="#ddd")
        d.text((ml - 8, y - 11), f"${mx*i/4:,.0f}", font=font(20), fill="#555", anchor="ra")
    bw = pw / len(days)
    for k, x in enumerate(days):
        y0 = mt + ph
        for v in vendors:
            val = daily[x].get(v, 0)
            if val <= 0:
                continue
            hh = ph * val / mx
            y0 -= hh
            d.rectangle((ml + k * bw + 1, y0, ml + (k + 1) * bw - 1, y0 + hh), fill=COLORS.get(v, "#999"))
        if k % max(len(days) // 6, 1) == 0:
            d.text((ml + k * bw, mt + ph + 8), x[5:], font=font(20), fill="#555")
    lx = ml
    for v in vendors:
        d.rectangle((lx, 590, lx + 16, 606), fill=COLORS.get(v, "#999"))
        d.text((lx + 22, 586), v, font=font(20), fill="#333")
        lx += 40 + 14 * len(v)
    im.save(out_path, optimize=True)


def shadow_section():
    """그림자(직접 대화) 구간 — ~/.brain_runs/shadow/*.json (기기별). 대장과 합치지 않고 따로 보인다."""
    files = sorted((pathlib.Path.home() / ".brain_runs" / "shadow").glob("*.json"))
    if not files:
        return "<h2>직접 대화(그림자)</h2><p>아직 측정 파일이 없다 — <code>scripts/shadow_refresh.py</code> 를 돌리면 생긴다.</p>", None
    byday = collections.defaultdict(collections.Counter)
    bymodel = collections.defaultdict(collections.Counter)
    ledger = collections.defaultdict(collections.Counter)
    hosts, since, until = [], None, None
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        hosts.append(f"{host_label(d.get('host'))} {d.get('since')}~{d.get('until')}")
        since = min(since, d["since"]) if since else d["since"]
        until = max(until, d["until"]) if until else d["until"]
        for r in d.get("rows", []):
            if r.get("kind") != "direct":
                continue
            byday[r["day"]][r["vendor"]] += r.get("usd") or 0
            c = bymodel[f'{r["vendor"]} · {r["model"]}']
            c["n"] += r.get("calls") or 0
            c["usd"] += r.get("usd") or 0
        for v, x in (d.get("ledger") or {}).items():
            ledger[v]["n"] += x.get("calls") or 0
            ledger[v]["usd"] += x.get("usd") or 0
    days = sorted(byday)
    dv = sorted({v for x in days for v in byday[x]}, key=lambda v: -sum(byday[x][v] for x in days))
    vend = collections.defaultdict(collections.Counter)
    for k, c in bymodel.items():
        v = k.split(" · ")[0]
        vend[v]["n"] += c["n"]; vend[v]["usd"] += c["usd"]
    rows = []
    for v, c in sorted(vend.items(), key=lambda kv: -kv[1]["usd"]):
        lg = ledger.get(v, {}).get("usd", 0)
        share = f'{100*c["usd"]/(c["usd"]+lg):.0f}%' if (c["usd"] + lg) else "-"
        rows.append((v, f'{c["n"]:,.0f}', f'${c["usd"]:,.0f}', f'${lg:,.0f}', share))
    top = [(k, f'{c["n"]:,.0f}', f'${c["usd"]:,.2f}') for k, c in sorted(bymodel.items(), key=lambda kv: -kv[1]["usd"])[:10]]
    h = ('<div class="shadow"><h2 style="margin-top:0">직접 대화(그림자) — fanout 대장에 안 잡히는 사용</h2>'
         f'<div class="note">세션 기록(claude·codex)을 정가로 환산한 <b>추정</b>이다 · 구독 청구액이 아니다 · 위 fanout 수치와 <b>합치지 않는다</b> · 기록 기기: {esc(", ".join(hosts))}</div>'
         + table(["벤더", "직접 대화 호출", "직접 대화 추정 $", "같은 기간 fanout 대장 $", "그림자 비중"], rows, right=range(1, 5))
         + "<h3>일별 직접 대화 추정 비용</h3>" + stacked(days, byday, dv)
         + "<h3>모델별 상위 10</h3>" + table(["벤더 · 모델", "호출", "추정 $"], top, right=[1, 2]) + "</div>")
    tot = sum(sum(byday[x].values()) for x in days)
    return h, (tot, since, until)



_QSUM = []   # (벤더, 항목, 남음 0~1, 초기화 시각) — 공간 맨 위 숫자용


def quota_section(daily, calls7):
    """🆕 261230 — 벤더별 **잔량·초기화 일정**과 **최근 7일 사용**을 한 곳에. 잔량은 각 벤더 자체 화면·API 값(`fanout --quota` 캐시)이다.
    조회는 빌드 때마다 새로 한다(grok 은 브라우저라 십수 초). 못 읽은 벤더는 못 읽었다고 적는다 — 빈칸을 0 으로 읽지 않는다."""
    import subprocess, sys as _sys
    base = pathlib.Path(__file__).resolve().parent.parent
    try:
        subprocess.run([_sys.executable, str(base / "src" / "fanout.py"), "--quota"], capture_output=True, timeout=300,
                       env={**__import__("os").environ, "BRAIN_CALLER": "<주소>"})
    except Exception:
        pass
    _sys.path.insert(0, str(base / "src"))
    import quota as _q
    try:
        cache = json.loads((pathlib.Path.home() / ".brain_runs" / "quota_cache.json").read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    now = datetime.datetime.now().astimezone()

    def rel(dt):
        sec = (dt - now).total_seconds()
        if sec <= 0:
            return "지금 초기화됨(다음 조회 때 갱신)"
        d, r = divmod(int(sec), 86400); h = r // 3600
        return f"{d}일 {h}시간 뒤" if d else f"{h}시간 {r % 3600 // 60}분 뒤"

    rows = []
    _QSUM.clear()
    for v in ("claude", "codex", "agy", "grok", "mimo"):
        ent = cache.get(v) or {}
        age = f'{(now.timestamp() - ent["t"]) / 60:.0f}분 전' if ent.get("t") else "-"
        for r in ent.get("rows") or []:
            rem = r.get("remaining")
            if rem is None:
                note = html.escape(str(r.get("note") or "잔량 값 없음"))[:80]
                rows.append((v, f'{r.get("group") or ""} {r.get("window") or ""}'.strip() or "-", "-", note, "-", age))
                continue
            used = round(100 * (1 - rem))
            bar = "█" * round(used / 10) + "░" * (10 - round(used / 10))
            dt = _q.reset_dt(r.get("reset"))
            dt = dt.astimezone() if dt else None
            _QSUM.append((v, re.sub(r"구독 \S+", "구독", f'{r.get("group") or ""} {r.get("window") or ""}').strip(), rem, dt))
            rst = f'{dt.strftime("%m-%d %H:%M")} ({rel(dt)})' if dt else "화면·API가 초기화 시각을 안 준다"
            rows.append((v, re.sub(r"구독 \S+@\S+|구독 \w+\*+@\S+", "구독", f'{r.get("group") or ""} · {r.get("window") or ""}'), f'{bar} {used}% 씀', f'남음 {round(100*rem)}%', rst, age))
    w7 = sorted(daily)[-7:]
    vs = sorted({v for d in w7 for v in daily[d]})
    wk = [(v, f'{calls7.get(v, 0):,}', f'${sum(daily[d].get(v, 0) for d in w7):,.2f}') for v in vs]
    return ('<h2>잔량·초기화 일정 (벤더 자체 값 · 서울 시각)</h2>'
            '<div class="note">값은 각 벤더 화면·API를 읽은 것이다(우리가 추정하지 않는다). 읽은 때가 오래됐으면 다음 갱신(6시간마다)을 기다린다. '
            '<b>달러 잔액이 아니라 구독 한도의 %다.</b></div>'
            + table(["벤더", "한도 항목", "사용", "남음", "다음 초기화", "읽은 때"], rows, right=[])
            + '<h3>최근 7일 사용 (fanout 대장 · 추정 $)</h3>' + table(["벤더", "호출", "추정 $"], wk, right=[1, 2]))

CSS = """/* 도구 창구형(배선팀) — 남음 %와 초기화가 주인공 · 서버가 .space 를 앞에 붙이므로 main 을 쓰지 않는다 */
.svc { background: #232a45; color: #eef0fa; border-radius: 18px; padding: 1.1rem 1.3rem; }
.svc .kind { margin: 0; font-size: .8rem; letter-spacing: .08em; color: #b7c0e6; }
.svc h1 { margin: .15rem 0 .35rem; font-size: 1.9rem; color: #fff; }
.svc .state { margin: 0; font-size: .95rem; color: #dfe3f5; }
.pill { display: inline-block; border-radius: 999px; padding: .05rem .6rem; background: #1f9d55; color: #fff; font-weight: 600; margin-right: .4rem; }
.pill.warn { background: #c27c0e; }
.nums { display: grid; grid-template-columns: repeat(3, 1fr); margin: 1rem 0 1.4rem; border-top: 1px solid #dde1f0; border-bottom: 1px solid #dde1f0; }
.nums p { margin: 0; padding: .8rem 1rem; font-size: .8rem; color: #566; }
.nums p + p { border-left: 1px solid #dde1f0; }
.nums b { display: block; font: 600 1.6rem/1.2 ui-monospace, Menlo, monospace; color: #3d4a7a; }
h2 { font-size: 1.15rem; margin: 1.8rem 0 .6rem; color: #3d4a7a; }
.note { font-size: .85rem; color: #667; margin-top: 1.2rem; }
summary { cursor: pointer; color: #3d4a7a; font-size: .95rem; }
@media (max-width: 600px) {
  .nums { grid-template-columns: 1fr; }
  .nums p + p { border-left: 0; border-top: 1px solid #dde1f0; }
  .nums b { font-size: 1.4rem; }
  .svc h1 { font-size: 1.5rem; }
}
@media (prefers-color-scheme: dark) {
  .svc { background: #2d3558; }
  .nums, .nums p + p { border-color: #3d4466; }
  .nums p, .note { color: #aab; }
  .nums b, h2, summary { color: #a9b6ee; }
}
"""


def _spend_table(rows, tot, d24=None, n=15):
    head = ["| 순위 | 직원 | 주간 $ | 비중 | 지난주 대비 | " + ("24시간 $ | " if d24 is not None else "") + "왜 큰가 |",
            "|---|---|---:|---:|---:|" + ("---:|" if d24 is not None else "") + "---|"]
    out = list(head)
    for i, r in enumerate(rows[:n], 1):
        prev = r.get("prev")
        delta = "-" if prev is None else (f"{r['total'] - prev:+,.0f}" + (f" ({100*(r['total']/prev-1):+.0f}%)" if prev > 1 else " (신규)"))
        c24 = f"{d24.get(r['who'], 0):,.0f} | " if d24 is not None else ""
        out.append(f"| {i} | {r['who']} | {r['total']:,.0f} | {100*r['share']:.1f}% | {delta} | {c24}{r['cause']} |")
    rest = sum(r["total"] for r in rows[n:])
    out.append(f"| | 나머지 {max(len(rows) - n, 0)}곳 | {rest:,.0f} | {100*rest/(tot or 1):.1f}% | | " + ("| " if d24 is not None else "") + " |")
    out.append(f"| | **합계** | **{tot:,.0f}** | | | " + ("| " if d24 is not None else "") + " |")
    return "\n".join(out)


def spenders_md():
    """🆕 261231 — 「누가 얼마나 쓰나」 한 화면: 직원별 클로드 비용(직접+fanout, 정가 환산) · 지난주 대비 · 24시간 · 원인 한 줄 · 다른 벤더 칸 · 한도 소진 예상.
    scripts/claude_spenders.py 가 센다(스크립트만, 모델 없음). 주차별 한 장은 reports/spenders_<주 시작>.md 로 남는다."""
    import subprocess, sys as _sys
    base = pathlib.Path(__file__).resolve().parent
    out = pathlib.Path.home() / ".brain_runs" / "claude_spenders.json"
    try:
        subprocess.run([_sys.executable, str(base / "claude_spenders.py"), "--json", str(out)], capture_output=True, timeout=900)
        d = json.loads(out.read_text(encoding="utf-8"))
    except Exception:
        return ""
    W, D = d["windows"]["week"], d["windows"]["24h"]
    d24 = {r["who"]: r["total"] for r in D["rows"]}
    tbl = _spend_table(W["rows"], W["total_usd"], d24)
    # 주차별 한 장(날짜 붙여 보존) — 지난 주는 확정, 이번 주는 진행 중
    rep = _proj() / "reports"
    try:
        for f in sorted(rep.glob("spenders_??????.json")):
            j = json.loads(f.read_text(encoding="utf-8"))
            rows, tot = j["rows"], j.get("total_usd", 0)
            f.with_suffix(".md").write_text(
                f"---\ntype: report\ndomain: code\nstatus: active\nprogram: multivendor-wiring\ncreated: {f.stem[-6:]}\nupdated: {datetime.date.today():%y%m%d}\n---\n"
                f"# 직원별 클로드 비용 — 주 시작 {j['week_start'][:16]}\n\n정가 환산 $ · 직접 대화+fanout · 맥미니 기록만.\n\n" + _spend_table(rows, tot) + "\n", encoding="utf-8")
    except Exception:
        pass
    mds = sorted(rep.glob("spenders_??????.md"))[-4:]
    links = " · ".join(f"[{m.stem[-6:]}주](/doc?p=Code/d260817_multivendor_cli_wiring/reports/{m.name})" for m in reversed(mds))
    # 다른 벤더 칸(fanout 호출 기준 · 원장 caller)
    ov = sorted(((r["who"], r["other_vendors"]) for r in W["rows"] if r.get("other_vendors")), key=lambda x: -sum(x[1].values()))[:10]
    vs = ["codex", "agy", "grok", "mimo"]
    otbl = ["| 직원 | " + " | ".join(vs) + " | 합 |", "|---|" + "---:|" * (len(vs) + 1)]
    for who, o in ov:
        otbl.append(f"| {who} | " + " | ".join(f"{o.get(v, 0):,.0f}" if o.get(v) else "-" for v in vs) + f" | {sum(o.values()):,.0f} |")
    note = ""
    try:
        w0 = datetime.datetime.fromisoformat(d["week_start"]); n0 = datetime.datetime.fromisoformat(d["now"])
        rem = next(q[2] for q in _QSUM if q[0] == "claude" and "all models" in q[1])
        rst = next(q[3] for q in _QSUM if q[0] == "claude" and "all models" in q[1])
        used = 1 - rem
        el = (n0 - w0).total_seconds() / 3600
        rate = used / el
        h_avg = rem / rate if rate else None
        ratio = (D["total_usd"] / 24) / (W["total_usd"] / el) if W["total_usd"] else 1
        h_now = h_avg / ratio if ratio else None
        f = lambda h: (n0 + datetime.timedelta(hours=h)).strftime("%m-%d %H시")
        gap = lambda h: (rst - (n0 + datetime.timedelta(hours=h))).total_seconds() / 3600
        verdict = lambda h: f"{f(h)} 바닥(초기화 {gap(h):.0f}시간 전)" if gap(h) > 0 else "초기화 전에는 바닥나지 않음"
        note = (f"**클로드 주간 한도 {100*used:.0f}% 사용(남음 {100*rem:.0f}%)**, 초기화 {rst.strftime('%m-%d %H시')}. "
                f"창 평균 속도면 {verdict(h_avg)}, 최근 24시간 속도(평균의 {ratio:.1f}배)면 {verdict(h_now)}. 한도 %는 모든 기기 합이고 아래 $는 맥미니뿐이다.")
    except Exception:
        pass
    rw = W.get("rewrite_usd", 0); cw = W.get("cache_write_usd", 0)
    why = (f"가장 큰 원인: **1시간 넘게 쉬었다 깨어난 세션이 대화 전체를 다시 쓰는 값 ${rw:,.0f}**(전체의 {100*rw/(W['total_usd'] or 1):.0f}%, 캐시 쓰기 ${cw:,.0f} 중). "
           f"캐시 유지는 거의 1시간짜리({100*(W.get('cache_write_1h_share') or 0):.0f}%)라 5분이 아니라 1시간이 기준이다.")
    return ("\n## 누가 얼마나 쓰나 — 직원별 클로드 비용 (정가 환산 $)\n\n" + note + "\n\n" + why + "\n\n" + tbl +
            f"\n\n지난주 합계 ${d.get('prev_week_total_usd', 0):,.0f} → 이번 주(진행 중) ${W['total_usd']:,.0f}. 주차별 기록: {links}\n"
            "\n### 다른 벤더 — fanout으로 부른 값(직원별 · 주간 · 추정 $)\n\n" + "\n".join(otbl) +
            "\n\ncodex 직접 사용(앱)은 60일 $237 · 36호출로 작고 기록에 직원 이름이 없어 못 가른다. Gemini(agy)·Grok·MiMo는 fanout으로만 쓰이므로 이 표가 전부다. 이 기기 기록만.\n"
            "\n### 공개(GitHub) 검토 — 추천: fanout 저장소 안에 넣는다(따로 저장소는 만들지 않는다)\n\n"
            "- **까닭 1** 세션별·프로젝트별 비용을 세는 공개 도구(ccusage 같은)가 이미 있어 단독 저장소는 겹친다. 우리만의 것은 「직원(주소)별 + fanout 원장 합산 + 두 번 세기 방지 + 한도 소진 예상」이고, 이는 fanout 쓰는 사람에게만 뜻이 있다.\n"
            "- **까닭 2** 새 공개 저장소는 사용자 승인이 필요하다 — fanout 저장소 안 갱신은 기존 승인 범위다.\n"
            "- **새지 않게** 직원 이름 규칙은 환경변수(`SPENDERS_NAME_REGEX`)로 빼 두었고 코드에 우리 주소·경로는 없다. 올리기 전 공개 점검(개인정보 0건)을 거친다.\n"
            "\n<p class=\"note\">직접 대화(세션 기록)+fanout으로 부른 클로드의 합. 구독 청구액이 아니라 토큰×단가 환산이다. 주간 창 " + f"{d['week_start'][5:16]}~{d['now'][5:16]}.</p>\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append")
    ap.add_argument("--days", type=int, default=60)
    a = ap.parse_args()
    paths = [pathlib.Path(p).expanduser() for p in (a.file or ["~/.brain_runs/ledger.jsonl"])]
    n = broken = 0
    first = last = None
    byv = collections.defaultdict(lambda: collections.Counter())
    byc = collections.defaultdict(lambda: collections.Counter())
    bym = collections.defaultdict(lambda: collections.Counter())
    kinds = collections.Counter()
    daily = collections.defaultdict(lambda: collections.Counter())
    dcalls = collections.Counter()
    calls7 = collections.Counter()
    _d7 = (datetime.date.today() - datetime.timedelta(days=6)).isoformat()
    for r in load(paths):
        if r.get("_broken"):
            broken += 1
            continue
        n += 1
        ts = (r.get("ts") or "")[:10]
        first = min(first, ts) if first else ts
        last = max(last, ts) if last else ts
        v = r.get("vendor") or "?"
        usd = r.get("usd") or 0.0
        src = r.get("usd_source") or "미제공"
        tk = r.get("tokens") or {}
        for c, key in ((byv, v), (byc, r.get("caller") or "(없음)"), (bym, f'{v} · {r.get("model") or "?"}')):
            c[key]["n"] += 1
            c[key]["err"] += 1 if r.get("error") else 0
            c[key]["in"] += tk.get("input") or 0
            c[key]["out"] += tk.get("output") or 0
            c[key]["usd_est"] += usd if src == "추정" else 0
            c[key]["usd_rep"] += usd if src not in ("추정", "미제공") else 0
        if r.get("error"):
            kinds[r.get("err_kind") or "(미분류)"] += 1
        daily[ts][v] += usd
        if ts >= _d7:
            calls7[v] += 1
        dcalls[ts] += 1
    cutoff = (datetime.date.fromisoformat(last) - datetime.timedelta(days=a.days)).isoformat()
    days = sorted(d for d in daily if d >= cutoff)
    vendors = sorted(byv, key=lambda v: -byv[v]["usd_est"])
    f = lambda x: f"{x:,.0f}"
    d2 = lambda x: f"${x:,.2f}"
    vt = [(v, f(c["n"]), f(c["err"]), f(c["in"]), f(c["out"]), d2(c["usd_rep"]), d2(c["usd_est"])) for v, c in sorted(byv.items(), key=lambda kv: -kv[1]["usd_est"])]
    top = lambda d, k: sorted(d.items(), key=lambda kv: -kv[1]["n"])[:k]
    ct = [(k, f(c["n"]), f(c["err"]), d2(c["usd_rep"]), d2(c["usd_est"])) for k, c in top(byc, 15)]
    mt_ = [(k, f(c["n"]), f(c["err"]), d2(c["usd_rep"]), d2(c["usd_est"])) for k, c in top(bym, 15)]
    kt = [(k, f(c)) for k, c in kinds.most_common(12)]
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    shadow_html, _st = shadow_section()
    quota_html = quota_section(daily, calls7)
    fan_tot = sum(sum(daily[x].values()) for x in days)
    fan_usd = f"${fan_tot:,.0f}"
    sh_usd = f"${_st[0]:,.0f}" if _st else "미측정"
    sh_period = f"{_st[1][5:]}~{_st[2][5:]}" if _st else "-"
    days_n = len(days)
    page = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>fanout 사용량·비용</title><style>
body{{font:15px/1.55 -apple-system,sans-serif;max-width:920px;margin:16px auto;padding:0 12px;color:#222}}
h1{{font-size:20px}}h2{{font-size:16px;margin-top:26px}}h3{{font-size:14px;margin:14px 0 4px}}table{{border-collapse:collapse;width:100%;margin:8px 0}}
th,td{{border-bottom:1px solid #e5e5e5;padding:4px 8px;text-align:left}}td.r{{text-align:right;font-variant-numeric:tabular-nums}}
.note{{background:#fff7e6;border-left:3px solid #d97706;padding:6px 10px;margin:8px 0;font-size:13px}}
.leg span{{margin-right:14px;font-size:13px}}.sc{{overflow-x:auto}}.shadow{{border-top:3px solid #d97706;background:#fffaf0;margin-top:34px;padding:14px 10px 4px}}.hint{{font-size:12px;color:#666;margin:0}}.sum{{font-size:16px;font-weight:600;background:#f3f4f6;padding:8px 12px;border-radius:6px;margin:8px 0}}th,td{{font-size:13px}}.leg i{{display:inline-block;width:10px;height:10px;margin-right:4px}}
</style></head><body>
<h1>fanout 사용량·비용 요약</h1>
<p><b>호출 수·사용량·실패를 보는 화면</b> · 마지막 생성 {now}<br><span style="color:#555">대장 {n:,}줄 · {first} ~ {last} · 깨진 줄 {broken}</span></p>
<div class="sum">fanout 대장 {fan_usd} · 직접 대화(그림자) 추정 {sh_usd} — 따로 셈, 합치지 않음<br><span style="font-weight:400;font-size:13px;color:#555">fanout {days_n}일 · 그림자 {sh_period}</span></div>
<p class="hint">사용량이며 잔량이 아니다 · 보고값과 추정값은 별도(합치지 않음).<br>하네스를 지난 호출만, 이 기기의 대장만 읽었다. 추정 $는 실제 청구액이 아니라 토큰×단가 환산치다.</p>
{quota_html}
{shadow_html}
<h2>fanout — 일별 추정 비용 (최근 {a.days}일, 벤더별 누적)</h2>{stacked(days, daily, vendors)}
<h2>벤더별</h2>{table(["벤더","호출","실패","입력 토큰","출력 토큰","벤더보고 $","추정 $"], vt, right=range(1,7))}
<h2>부른 쪽(caller)별 상위 15 — 호출 수 순</h2>{table(["caller","호출","실패","벤더보고 $","추정 $"], ct, right=range(1,5))}
<h2>모델별 상위 15 — 호출 수 순</h2>{table(["벤더 · 모델","호출","실패","벤더보고 $","추정 $"], mt_, right=range(1,5))}
<h2>실패 갈래(err_kind)</h2>{table(["갈래","건수"], kt, right=[1])}
<p style="font-size:13px;color:#555;overflow-wrap:anywhere">갱신: <code>python3 Code/d260817_multivendor_cli_wiring/scripts/build_stats_page.py</code> (대장 <code>~/.brain_runs/ledger.jsonl</code>) · 사다리 정본: Code/d260817_multivendor_cli_wiring/VENDOR_LADDER.md</p>
<script>document.querySelectorAll(".chart").forEach(function(e){{e.scrollLeft=e.scrollWidth}})</script></body></html>"""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "stats.html").write_text(page, encoding="utf-8")
    preview(days, daily, dcalls, vendors, OUT / "preview.png", _st[0] if _st else None)
    _old = (OUT / "index.md").read_text(encoding="utf-8") if (OUT / "index.md").exists() else ""
    _keep = _old[_old.index("\n## 최근"):] if "\n## 최근" in _old else ""   # 261225 — 손으로 쓴 `## ` 절(규칙 숙지 등)은 다시 만들 때 지우지 않는다
    _ok = {v for v, *_ in _QSUM}
    _miss = [v for v in ("claude", "codex", "agy", "grok", "mimo") if v not in _ok]
    _pct = [q for q in _QSUM if q[2] is not None and q[2] < 1]
    _tight = min(_pct, key=lambda q: q[2]) if _pct else None
    _soon = min((q for q in _QSUM if q[3] and q[3] > datetime.datetime.now().astimezone()), key=lambda q: q[3], default=None)
    _state = ('<span class="pill">● 5곳 모두 읽힘</span>' if not _miss else f'<span class="pill warn">● {len(_miss)}곳 못 읽음 ({", ".join(_miss)})</span>')
    if _tight and _tight[2] < 0.1:
        _state = f'<span class="pill warn">● {_tight[0]} 한도 {round(100*_tight[2])}% 남음</span>' + ("" if not _miss else f' ({", ".join(_miss)} 못 읽음)')
    _t1 = f'{round(100*_tight[2])}%' if _tight else "-"
    _t1n = f'{_tight[0]} · {_tight[1]}' if _tight else "읽은 값 없음"
    _t2 = _soon[3].strftime("%m-%d %H:%M") if _soon else "-"
    _t2n = f'다음 초기화 · {_soon[0]} {_soon[1]}' if _soon else "다음 초기화"
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    (OUT / "index.md").write_text(f"""---
title: 배선팀 — fanout
color: "#3d4a7a"
layout: default
app: _meta/site/@proj_multivendor-wiring/stats.html
app_preview: preview.png
---

<div class="svc">
<p class="kind">도구 · 다른 회사 AI 호출 창구(fanout)</p>
<h1>벤더 한도·사용량</h1>
<p class="state">{_state} 읽은 때 {now}</p>
</div>

<div class="nums">
<p><b>{_t1}</b>남음 · 가장 빠듯한 한도<br>{_t1n}</p>
<p><b>{_t2}</b>{_t2n}</p>
<p><b>{fan_usd}</b>fanout 대장 {days_n}일 추정 비용</p>
</div>

벤더별 사용 %·남음·초기화 시각과 일별 비용 그림은 아래 **사용량 화면**에서 본다(6시간마다 새로 조회).

## 지금 하는 일

- 벤더 5곳의 잔량을 6시간마다 읽어 이 화면에 올린다
- 새 판은 올라간 상태(fanout 2.58.0) — 다음 업그레이드도 같은 저장소에 올린다

{spenders_md()}
<p class="note">직접 대화(그림자) 추정 {sh_usd}({sh_period})는 fanout 비용과 따로 센다 — 합치지 않는다. 사용량이지 잔량이 아니다.</p>
""" + _keep, encoding="utf-8")
    print(f"✅ {OUT}/stats.html — 대장 {n}줄 · 깨진 {broken} · 일 {len(days)}")


if __name__ == "__main__":
    main()
    try:      # 270102 — Grok 몫 80% 경보(자기 몫을 넘긴 직원에게만, 창마다 한 번). 페이지 빌드가 6시간마다 도니 같이 돌린다
        import subprocess as _sp
        _sp.run([sys.executable, str(pathlib.Path(__file__).resolve().parent / "grok_share_alert.py")], capture_output=True, timeout=120)
    except Exception:
        pass
