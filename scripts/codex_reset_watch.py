#!/usr/bin/env python3
"""codex 초기화 공지 **상시 감시** — 사람이 말해 주지 않아도 알림이 뜨게 한다 (261025).

왜: 공지를 읽는 도구(`quota.codex_reset_signal`)는 **누가 fanout 을 부를 때만** 돈다. 아무도 안 부르면 공지가 떠도 아무도 모른다.
게다가 글 형식이 바뀌면(「Day 20/ Rest and reset」) 분류기가 놓쳤다(261025 실제 사건: 사용자가 직접 알려 줬다).
이 스크립트는 launchd 가 30분마다 부른다 — 한 번 돌고 끝난다(상주 프로세스 없음).

하는 일: ① 피드를 받아 캐시 갱신 ② 공지 상태 판정(`quota.codex_reset_state`) ③ 예고 글에서 **도착 기한**을 읽는다(서부 시각 → 한국 시각)
④ 최신 codex 주간 잔량을 세션 기록에서 읽는다 ⑤ `~/.brain_runs/codex_reset_alert.json` 에 현황을 쓴다 ⑥ 상태가 바뀔 때만 macOS 알림.
알림은 사용자에게만 간다 — 팀장·세션에게 자동으로 보내지 않는다(그건 사람이 정한다).

    python3 scripts/codex_reset_watch.py            # 한 번 돌고 알림
    python3 scripts/codex_reset_watch.py --status   # 알림 없이 현황만 보인다
    python3 scripts/codex_reset_watch.py --self-test
"""
import argparse, datetime, glob, json, os, pathlib, re, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import quota  # noqa: E402

BASE = pathlib.Path(os.path.expanduser("~/.brain_runs"))
ALERT = BASE / "codex_reset_alert.json"
STATE = BASE / "codex_reset_watch_state.json"
KST = datetime.timezone(datetime.timedelta(hours=9))
USD_PER_PCT = 7.05          # 주간 한도 1% ≈ 정가 환산 $7.05 (261020: 78% ≈ $550). 추정이다
BLIND_RUNS = 2              # 30분 간격 2회(=1시간) 연속 피드 실패면 「눈이 멀었다」 알림
SOON_MIN = 60               # 기한이 이 안으로 들어오면 한 번 더 알린다
JUMP_PP = 0.03              # 잔량이 이만큼(3%p) 오르면 「잔량 점프」


def pacific(dt):
    from zoneinfo import ZoneInfo
    return dt.astimezone(ZoneInfo("America/Los_Angeles"))


def eta_from_posts(posts, ann_at):
    """예고 글 이후 같은 사람이 올린 시각 문구 → 도착 **기한**(UTC). 못 읽으면 None.
    규칙: 「by midnight」=글 시각 이후 첫 서부 자정 · 「before 10am (tomorrow)」=서부 날짜 +1(tomorrow) 또는 같은 날 10시 ·
    「by eod」=서부 그날 24시 · 「within N hours」=글 시각 + N시간."""
    try:
        txt = " ".join(p["text"] for p in sorted(posts, key=lambda p: p["at"]) if p["at"] >= ann_at.isoformat()[:19] and p.get("text"))
        base = pacific(ann_at)
        m = re.search(r"within (?:the next )?(\d+) hours?", txt, re.I)
        if m:
            return ann_at + datetime.timedelta(hours=int(m.group(1))), "within"
        m = re.search(r"before (\d{1,2})\s*(am|pm)", txt, re.I)
        if m:
            h = int(m.group(1)) % 12 + (12 if m.group(2).lower() == "pm" else 0)
            day = base.date() + datetime.timedelta(days=1 if re.search(r"tomorrow", txt, re.I) else 0)
            return datetime.datetime(day.year, day.month, day.day, h, tzinfo=base.tzinfo).astimezone(datetime.timezone.utc), "before"
        if re.search(r"by midnight", txt, re.I):
            day = base.date() + datetime.timedelta(days=1)
            return datetime.datetime(day.year, day.month, day.day, tzinfo=base.tzinfo).astimezone(datetime.timezone.utc), "midnight"
        if re.search(r"by eod", txt, re.I):
            day = base.date() + datetime.timedelta(days=1)
            return datetime.datetime(day.year, day.month, day.day, tzinfo=base.tzinfo).astimezone(datetime.timezone.utc), "eod"
    except Exception:
        pass
    return None


def fetch_raw(timeout=15):
    """추적기 원본 전체(글 + **추적기가 직접 분류한 events**). 실패 None. 전용 캐시 `codex_reset_feed_raw.json` 에 저장."""
    import urllib.request
    try:
        req = urllib.request.Request(quota.CODEX_RESET_FEED, headers={"User-Agent": "brain-fanout"})
        raw = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))
        (BASE / "codex_reset_feed_raw.json").write_text(json.dumps({"t": time.time(), "raw": raw}, ensure_ascii=False), encoding="utf-8")
        return raw
    except Exception:
        return None


def posts_of(raw):
    return [{"at": t.get("at"), "text": t.get("text"), "url": t.get("url"), "conv": t.get("conversation_id")}
            for t in (raw or {}).get("tweets") or [] if t.get("at")]


def state_from_events(events, now, window_start=None):
    """추적기 events(글 문구와 무관하게 추적기가 type=reset 으로 분류 + 운영자 관측 `reset_observed`) → quota.codex_reset_state 와 같은 모양.
    🔴 글 문구는 매번 바뀐다(「Reset」「Le limit reset」「and reset」「Rest and reset」…) — 문구 정규식만으론 다음 변주를 놓친다."""
    try:
        evs = []
        for e in events or []:
            if e.get("type") != "reset" and e.get("group") != "reset":
                continue
            at = quota._ts(e.get("announced_at"))
            if at and at <= now:
                evs.append((at, e))
        if not evs:
            return None
        at, e = max(evs, key=lambda x: x[0])
        obs = quota._ts(e.get("observed_at")) if e.get("observation_result") == "reset_observed" else None
        done_t = obs if (obs and obs >= at) else (window_start if (window_start and window_start > at) else None)
        age = lambda t: (now - t).total_seconds() / 3600
        if done_t is not None:
            return {"state": "just_done", "at": done_t.isoformat(), "text": e.get("summary"), "url": e.get("url"), "age_h": age(done_t)} \
                if age(done_t) <= quota.CODEX_DONE_RECENT_H else None
        if 0 <= age(at) <= quota.CODEX_ANNOUNCE_WINDOW_H:
            return {"state": "imminent", "at": at.isoformat(), "text": e.get("summary"), "url": e.get("url"), "age_h": age(at)}
    except Exception:
        pass
    return None


_DAY = re.compile(r"^\s*day \d+\s*/", re.I)


def latest_quota():
    """세션 기록에서 가장 최근 codex 주간 잔량 → (남음 0~1, 다음 리셋 UTC, 기록 시각 UTC). 못 읽으면 (None,None,None)."""
    files = sorted(glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/rollout-*.jsonl")), key=lambda f: os.path.getmtime(f) if os.path.exists(f) else 0, reverse=True)[:40]   # 새로 시작한 짧은 세션엔 주간 잔량 줄이 아직 없다 — 6개로는 못 찾는다(261027 오경보 원인)
    best = None
    for f in files:
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 200000))
                lines = fh.read().decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        for l in reversed(lines):
            if '"token_count"' not in l:
                continue
            try:
                d = json.loads(l)
                rl = d["payload"].get("rate_limits") or {}
                pr = rl.get("primary") or {}
                if pr.get("used_percent") is None or pr.get("window_minutes") != 10080:
                    continue
                at = quota._ts(d.get("timestamp"))
                if at and (best is None or at > best[2]):
                    best = (1 - pr["used_percent"] / 100, datetime.datetime.fromtimestamp(pr["resets_at"], datetime.timezone.utc), at)
            except (ValueError, KeyError, TypeError):
                continue
            break
    cache = BASE / "codex_reset_quota_last.json"
    if best:
        try:
            cache.write_text(json.dumps({"rem": best[0], "reset_at": best[1].isoformat(), "at": best[2].isoformat()}), encoding="utf-8")
        except OSError:
            pass
        return best
    try:                                  # 못 읽으면 직전에 읽은 값을 쓴다(창 시작을 모르면 옛 예고가 새 예고로 보인다)
        c = json.loads(cache.read_text(encoding="utf-8"))
        return (c["rem"], quota._ts(c["reset_at"]), quota._ts(c["at"]))
    except (OSError, ValueError, KeyError):
        return (None, None, None)


def build(now=None, posts=None, quota_now=None, events=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    rem, reset_at, qat = quota_now if quota_now is not None else latest_quota()
    ws = (reset_at - datetime.timedelta(days=7)) if reset_at else None
    st_rx = quota.codex_reset_state(posts or [], now=now, window_start=ws)
    st_ev = state_from_events(events, now, ws)
    # 추적기가 이미 초기화를 관측했으면(나이와 무관) 그보다 앞선 예고 글은 지난 일이다 — 우리 잔량 기록이 낡아 창 시작을 모를 때 옛 글이 새 예고로 보이는 오경보 방지(261028 21:55)
    obs_ts = [quota._ts(e.get("observed_at")) for e in events or [] if e.get("observation_result") == "reset_observed" and e.get("observed_at")]
    obs_last = max([t for t in obs_ts if t and t <= now], default=None)
    if obs_last and st_rx and st_rx["state"] == "imminent" and quota._ts(st_rx["at"]) <= obs_last:
        st_rx = None
    # 예고(imminent)는 둘 중 하나만 잡아도 올린다(놓침이 비싸다). 완료는 추적기 관측·우리 잔량 기록을 우선한다.
    st = st_ev if st_ev else st_rx
    if st_rx and st_rx["state"] == "imminent" and (not st_ev or st_ev["state"] != "imminent") and not (st_ev and st_ev["state"] == "just_done" and quota._ts(st_ev["at"]) > quota._ts(st_rx["at"])):
        st = st_rx
    # 재현율 우선 보조선: 새 「Day N/」 글은 문구와 상관없이 「초기화 문구 확인」으로 한 번 알린다(오탐 비용은 알림 한 번, 미탐 비용은 수백 달러)
    day_posts = sorted([p for p in posts or [] if _DAY.search(p.get("text") or "") and quota._ts(p["at"]) and now - quota._ts(p["at"]) <= datetime.timedelta(hours=12)],
                       key=lambda p: p["at"])
    out = {"updated": now.astimezone(KST).isoformat(timespec="seconds"), "state": (st or {}).get("state", "quiet"),
           "remaining": rem, "quota_as_of": qat.astimezone(KST).isoformat(timespec="seconds") if qat else None,
           "window_ends": reset_at.astimezone(KST).isoformat(timespec="minutes") if reset_at else None,
           "waste_usd_est": round(rem * 100 * USD_PER_PCT) if rem is not None else None,
           "sources": [n for n, x in (("tracker_events", st_ev), ("text_rules", st_rx)) if x],
           "day_post": ({"at": day_posts[-1]["at"], "text": (day_posts[-1].get("text") or "")[:100], "url": day_posts[-1].get("url")} if day_posts else None)}
    if st:
        out.update({"announce_at": st["at"], "url": st.get("url"), "text": (st.get("text") or "")[:120]})
        if st["state"] == "imminent":
            ann_at = quota._ts(st["at"])
            # 기한은 **가장 최근 예고 글 이후**의 시각 문구로만 읽는다(이전 예고의 「By midnight」를 끌어오면 안 된다 — 261026 실제 버그:
            # Day 21 예고에 Day 20 의 기한이 붙어 「-1367분 남음」이 떴다). 예고 글 = 분류기가 announce 로 본 것 중 가장 늦은 Day 글, 없으면 판정 글.
            cands = [quota._ts(p["at"]) for p in posts if _DAY.search(p.get("text") or "") and quota._ts(p["at"]) and quota._ts(p["at"]) <= ann_at]
            first = max(cands) if cands else ann_at
            eta = eta_from_posts(posts, first)
            if eta:
                out["eta_deadline_kst"] = eta[0].astimezone(KST).isoformat(timespec="minutes")
                out["eta_kind"] = eta[1]
                out["minutes_left"] = round((eta[0] - now).total_seconds() / 60)
    return out


def message(a, why=None):
    if why == "blind":
        return "⚠️ codex 초기화 감시 눈멀음", "추적기 피드를 1시간 넘게 못 받았다 — 공지를 놓칠 수 있다. 직접 확인하라"
    if why == "jump":
        return "❓ codex 잔량 점프 — 검증 필요", "잔량이 정기 점검 사이에 올랐다(현재 %.0f%%) — 초기화인지 확인하라" % ((a["remaining"] or 0) * 100)
    if why == "day" and a.get("day_post"):
        return "❓ 새 Day 글 — 초기화 문구 확인", "「%s」 (자동 분류 못 함) %s" % (a["day_post"]["text"][:60], a["day_post"].get("url") or "")
    rem = "" if a["remaining"] is None else " · 잔량 %.0f%%(약 $%s 버려질 수 있음)" % (a["remaining"] * 100, a["waste_usd_est"])
    if a["state"] == "imminent":
        eta = ""
        if a.get("eta_deadline_kst"):
            eta = " · 늦어도 %s(%s분 남음)" % (a["eta_deadline_kst"][5:16].replace("T", " "), a.get("minutes_left"))
        return "🚨 codex 초기화 공지", "예고됨%s%s — 남은 codex 를 지금 써라" % (eta, rem)
    if a["state"] == "just_done":
        return "🔄 codex 초기화됨", "새 주간 창이 시작됐다%s" % rem
    return "codex 초기화 감시", "특이 사항 없음%s" % rem


def notify(title, body):
    try:
        s = lambda x: x.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.run(["osascript", "-e", 'display notification "%s" with title "%s" sound name "Glass"' % (s(body), s(title))],
                       timeout=10, check=False, capture_output=True)
    except Exception:
        pass


def decide(a, prev):
    """알림을 낼지 — (낼 이유 | None, 새 상태). 같은 상태·같은 예고는 다시 알리지 않는다.
    이유: new(예고·완료) · soon(기한 60분 전) · day(새 Day 글, 분류 못 해도) · blind(피드가 1시간 넘게 안 받힌다 = 감시가 눈이 멀었다)."""
    key = (a["state"], (a.get("announce_at") or "")[:16] or None)   # 초 단위는 창 시작 추정이 흔들려 같은 건을 새 건으로 읽는다(261031 이중 WAKE)
    same = prev.get("key") == list(key)
    fails = 0 if a.get("feed_ok", True) else prev.get("fail_runs", 0) + 1
    why = None
    if a["state"] in ("imminent", "just_done") and not same:
        why = "new"
    elif a["state"] == "imminent" and a.get("minutes_left") is not None and a["minutes_left"] <= SOON_MIN and not prev.get("soon_sent"):
        why = "soon"
    elif a.get("day_post") and a["day_post"]["at"] != prev.get("day_seen") and a["state"] == "quiet":
        why = "day"
    elif fails == BLIND_RUNS:
        why = "blind"
    elif a.get("remaining") is not None and prev.get("rem") is not None and a["remaining"] - prev["rem"] >= JUMP_PP:
        why = "jump"      # 미검출 탐지: 문구·추적기와 무관하게 잔량이 정기 점검 사이에 올랐다 → 나를 깨워 검증
    st = {"rem": a.get("remaining") if a.get("remaining") is not None else prev.get("rem"), "key": list(key), "soon_sent": (prev.get("soon_sent") if same else False) or why == "soon",
          "day_seen": (a["day_post"]["at"] if a.get("day_post") else prev.get("day_seen")), "fail_runs": fails}
    return why, st


def run(status_only=False, notify_user=True, state_path=None):
    BASE.mkdir(parents=True, exist_ok=True)
    raw = fetch_raw()
    if raw is None:                      # 한 번 더 — 그래도 안 되면 **직전에 받은 원본**을 쓴다(없으면 글 캐시)
        time.sleep(3)
        raw = fetch_raw()
    feed_ok = raw is not None
    if not feed_ok:
        try:
            raw = json.loads((BASE / "codex_reset_feed_raw.json").read_text(encoding="utf-8")).get("raw")
        except (OSError, ValueError):
            raw = None
    posts, events = posts_of(raw), (raw or {}).get("events") or []
    if feed_ok:                           # fanout 쪽 읽기 경로(quota.codex_reset_signal)도 같은 글을 보게 글 캐시를 맞춰 둔다
        try:
            (BASE / "codex_reset_feed.json").write_text(json.dumps({"t": time.time(), "ok": True, "posts": posts}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    a = build(posts=posts, events=events)
    a["feed_ok"] = feed_ok
    sp = state_path or STATE
    try:
        prev = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prev = {}
    why, st = decide(a, prev)
    a["notified"] = why
    tmp = ALERT.with_suffix(".tmp")
    tmp.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ALERT)
    print(json.dumps(a, ensure_ascii=False))
    if not status_only:
        if why:
            # 알림 이력 — 나중에 실제 초기화와 맞춰 **틀린 알림 비율**을 잰다(정밀도). 알림 사유·근거 글·판정 출처를 남긴다.
            try:
                with open(BASE / "codex_reset_watch_history.jsonl", "a", encoding="utf-8") as hf:
                    hf.write(json.dumps({"ts": a["updated"], "why": why, "state": a["state"], "sources": a.get("sources"),
                                         "text": a.get("text") or (a.get("day_post") or {}).get("text"), "url": a.get("url"),
                                         "eta": a.get("eta_deadline_kst"), "remaining": a.get("remaining")}, ensure_ascii=False) + "\n")
            except OSError:
                pass
            notify(*message(a, why))
        sp.write_text(json.dumps(st), encoding="utf-8")
    return a


def _self_test():
    n = 0
    U = datetime.timezone.utc
    t = lambda s: datetime.datetime.fromisoformat(s).replace(tzinfo=U)
    # 실제 글: 10/25 03:39Z 「Day 20/ Rest and reset」 + 03:40Z 「By midnight PST」 → 서부 10/24 20:39(PDT) → 10/25 00:00 PDT = 07:00Z
    posts = [{"at": "2026-10-25T03:39:00+00:00", "text": "Day 20/ Rest and reset", "conv": "c1", "url": "u"},
             {"at": "2026-10-25T03:40:00+00:00", "text": "By midnight PST", "conv": "c1", "url": "u"}]
    e = eta_from_posts(posts, t("2026-10-25T03:39:00"))
    assert e and e[0] == t("2026-10-25T07:00:00") and e[1] == "midnight", e; n += 1
    # 10/22 06:55Z 「Lands tomorrow before 10am PST」(서부 10/21 23:55) → tomorrow = 10/22 10:00 PDT = 17:00Z (실제 도착 17:09Z)
    p2 = [{"at": "2026-10-22T06:55:22+00:00", "text": "Day 17/ it's reset day today"}, {"at": "2026-10-22T06:55:54+00:00", "text": "Lands tomorrow before 10am PST."}]
    e = eta_from_posts(p2, t("2026-10-22T06:55:22"))
    assert e and e[0] == t("2026-10-22T17:00:00"), e; n += 1
    e = eta_from_posts([{"at": "2026-10-15T04:55:00+00:00", "text": "Landing within the next 2 hours"}], t("2026-10-15T04:55:00"))
    assert e and e[0] == t("2026-10-15T06:55:00") and e[1] == "within"; n += 1
    assert eta_from_posts([{"at": "2026-10-25T03:39:00+00:00", "text": "Hello"}], t("2026-10-25T03:39:00")) is None; n += 1
    a = build(now=t("2026-10-25T04:00:00"), posts=posts, quota_now=(0.95, t("2026-10-30T17:40:00"), t("2026-10-25T03:52:00")))
    assert a["state"] == "imminent" and a["minutes_left"] == 180 and a["waste_usd_est"] == 670, a; n += 1
    why, st = decide(a, {}); assert why == "new"; n += 1
    why2, st2 = decide(a, st); assert why2 is None, "같은 예고를 다시 알렸다"; n += 1
    a2 = build(now=t("2026-10-25T06:30:00"), posts=posts, quota_now=(0.95, t("2026-10-30T17:40:00"), t("2026-10-25T06:20:00")))
    why3, st3 = decide(a2, st2); assert why3 == "soon", a2; n += 1
    why4, _ = decide(a2, st3); assert why4 is None; n += 1
    # 초기화가 이미 일어났다(새 창 시작 > 예고) → just_done, imminent 아님
    a3 = build(now=t("2026-10-25T07:30:00"), posts=posts, quota_now=(1.0, t("2026-11-01T07:10:00"), t("2026-10-25T07:20:00")))
    assert a3["state"] == "just_done", a3; n += 1
    why5, _ = decide(a3, st3); assert why5 == "new"; n += 1
    quiet = build(now=t("2026-10-25T04:00:00"), posts=[], quota_now=(0.9, t("2026-10-30T17:40:00"), t("2026-10-25T03:00:00")))
    assert quiet["state"] == "quiet"; why6, _ = decide(quiet, {}); assert why6 is None; n += 1
    assert "공지" in message(a)[0] and "$670" in message(a)[1]; n += 1
    # ── 문구가 또 바뀌어도(분류기가 모르는 문구) 놓치지 않는다 ──
    q = (0.95, t("2026-10-30T17:40:00"), t("2026-10-25T03:52:00"))
    weird = [{"at": "2026-10-25T03:39:00+00:00", "text": "Day 21/ Tank refilled soon ♻️", "conv": "c9", "url": "u9"}]
    assert quota.codex_reset_state(weird, now=t("2026-10-25T04:00:00")) is None, "정규식이 이 문구를 안다면 시험이 무의미하다"; n += 1
    aw = build(now=t("2026-10-25T04:00:00"), posts=weird, quota_now=q)
    assert aw["state"] == "quiet" and aw["day_post"], aw; n += 1
    whyw, stw = decide(aw, {}); assert whyw == "day", whyw; n += 1               # 못 알아봐도 「Day 글 확인」 알림은 나간다
    assert decide(aw, stw)[0] is None; n += 1                                      # 같은 글은 한 번만
    ev = [{"type": "reset", "group": "reset", "summary": "Tank refilled soon", "announced_at": "2026-10-25T03:39:00Z", "url": "u9"}]
    ae = build(now=t("2026-10-25T04:00:00"), posts=weird, quota_now=q, events=ev)
    assert ae["state"] == "imminent" and ae["sources"] == ["tracker_events"], ae; n += 1   # 추적기 분류만으로도 「임박」
    ev2 = [dict(ev[0], observation_result="reset_observed", observed_at="2026-10-25T06:50:00Z")]
    ao = build(now=t("2026-10-25T07:30:00"), posts=weird, quota_now=(0.97, t("2026-10-30T17:40:00"), t("2026-10-25T07:20:00")), events=ev2)
    assert ao["state"] == "just_done", ao; n += 1                                  # 추적기가 관측했으면 완료
    # 감시 눈멀음: 피드 실패 2회 연속이면 한 번 알린다
    prev, whys = {}, []
    for i in range(8):
        w, prev = decide({"state": "quiet", "feed_ok": False}, prev); whys.append(w)
    assert whys.count("blind") == 1 and whys[1] == "blind", whys; n += 1
    old = [{"at": "2026-10-25T03:39:00+00:00", "text": "Day 20/ Rest and reset", "conv": "c1"}, {"at": "2026-10-25T03:40:00+00:00", "text": "By midnight PST", "conv": "c1"},
           {"at": "2026-10-26T05:21:00+00:00", "text": "Day 21/ But today is a reset.", "conv": "c2", "url": "u21"}]
    an = build(now=t("2026-10-26T05:50:00"), posts=old, quota_now=(0.87, t("2026-11-01T06:10:00"), t("2026-10-26T05:40:00")))
    assert an["state"] == "imminent" and "eta_deadline_kst" not in an and "minutes_left" not in an, an; n += 1   # 이전 예고 기한이 새 예고에 새면 안 된다
    w1, s1 = decide({"state": "quiet", "feed_ok": True, "remaining": 0.50}, {}); assert w1 is None
    w2, s2 = decide({"state": "quiet", "feed_ok": True, "remaining": 0.52}, s1); assert w2 is None; n += 1     # 작은 오름(측정 오차)은 무시
    w3, _ = decide({"state": "quiet", "feed_ok": True, "remaining": 0.98}, s2); assert w3 == "jump"; n += 1   # 공지·추적기가 놓쳐도 잔량 점프는 잡는다
    ev3 = [{"type": "reset", "announced_at": "2026-10-28T06:35:38Z", "observation_result": "reset_observed", "observed_at": "2026-10-28T06:35:38Z"}]
    p3 = [{"at": "2026-10-28T02:42:53+00:00", "text": "Day 23/ Just kidding, today is a reset.", "conv": "c3", "url": "u3"}]
    ao3 = build(now=t("2026-10-28T12:55:00"), posts=p3, quota_now=(0.93, t("2026-11-02T06:10:00"), t("2026-10-28T00:25:00")), events=ev3)
    assert ao3["state"] == "quiet", ao3; n += 1      # 관측 6시간 뒤 + 우리 잔량 기록은 낡음 → 옛 예고를 다시 예고로 보면 안 된다
    print("codex_reset_watch 자체 테스트 통과 ✅ (%d개 단언)" % n)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--wait", action="store_true", help="알림 사유가 생길 때까지 INTERVAL 초마다 돌다가, 생기면 한 줄 출력하고 끝난다 — 백그라운드로 걸어 두면 그 종료가 세션을 깨운다(팀장·사용자 알림 없음)")
    ap.add_argument("--interval", type=int, default=1800)
    ar = ap.parse_args()
    if ar.self_test:
        _self_test()
    elif ar.wait:
        while True:
            try:
                a = run(notify_user=False, state_path=BASE / "codex_reset_watch_state_wait.json")
            except Exception as e:      # 한 번의 실패로 감시가 죽지 않는다
                a = {}
                print("run 실패:", e, file=sys.stderr)
            if a.get("notified"):
                m = message(a, a["notified"])
                if a.get("state") == "just_done":      # 초기화 완료는 사용자에게도 바로 알린다(팀장은 깨우지 않는다)
                    notify(*m)
                print("WAKE %s | %s | %s | %s | %s" % (a["notified"], m[0], m[1], a.get("url") or "", a.get("updated")))
                sys.exit(0)
            time.sleep(ar.interval)
    else:
        run(status_only=ar.status)
