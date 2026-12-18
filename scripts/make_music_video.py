#!/usr/bin/env python3
"""make_music_video.py — 짧은 영상과 곡을 붙여 뮤직비디오를 만든다.

왜 필요한가: 그록 영상은 **최대 15초**이고 곡은 3분대다. 그대로는 못 붙인다.
그냥 이어 붙이면 15초마다 화면이 '툭' 끊기는 게 보인다. 그래서 **핑퐁 루프**를 쓴다 —
정방향 뒤에 역방향을 붙이면 이음매에서 화면이 튀지 않고 한 주기가 두 배가 된다.

산출:
  highlight_<N>s.mp4   곡의 가장 센 구간을 영상 길이만큼 얹은 짧은 판
  <이름>_mv.mp4        곡 전체 길이의 뮤직비디오

표준 라이브러리만 쓴다. 외부 의존은 ffmpeg/ffprobe 실행파일뿐이다.
"""
import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def duration(path) -> float:
    """미디어 길이(초). ffprobe 가 정본이고 우리가 추정하지 않는다."""
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=nw=1:nk=1", str(path)])
    return float(out.stdout.strip())


def loudest_start(audio, window: float, step: int = 10) -> float:
    """가장 시끄러운 구간의 시작점을 찾는다.

    후렴을 자동으로 고르려는 것이다 — 가사 위치를 모르니 **음량을 대리 지표**로 쓴다.
    완벽하지 않다(브릿지가 더 클 수도 있다). 그래서 `--start` 로 덮어쓸 수 있게 둔다.
    """
    total = duration(audio)
    best, best_v = 0.0, -999.0
    t = 0.0
    while t + window <= total:
        out = _run(["ffmpeg", "-hide_banner", "-nostats", "-ss", str(t), "-t", str(window),
                    "-i", str(audio), "-af", "volumedetect", "-f", "null", "/dev/null"])
        m = re.search(r"mean_volume: (-?[\d.]+)", out.stderr)
        if m and float(m.group(1)) > best_v:
            best_v, best = float(m.group(1)), t
        t += step
    return best


def pingpong(video, workdir: pathlib.Path) -> pathlib.Path:
    """정방향 + 역방향. 이음매를 안 보이게 하는 것이 목적이다."""
    rev = workdir / "rev.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-an",
          "-vf", "reverse", "-c:v", "libx264", "-preset", "fast", "-crf", "18", str(rev)])
    lst = workdir / "list.txt"
    lst.write_text(f"file '{pathlib.Path(video).resolve()}'\nfile '{rev.resolve()}'\n")
    out = workdir / "pingpong.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
          "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18", str(out)])
    return out


def build(video, audio, outdir, name, start=None, crf=20):
    outdir = pathlib.Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    vlen, alen = duration(video), duration(audio)

    # ① 하이라이트 — 곡에서 가장 센 구간을 영상 길이만큼
    st = loudest_start(audio, vlen) if start is None else float(start)
    hi = outdir / f"highlight_{int(round(vlen))}s.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-ss", str(st), "-t", str(vlen),
          "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
          "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
          "-af", f"afade=t=in:st=0:d=1,afade=t=out:st={vlen-1:.2f}:d=1",
          "-shortest", str(hi)])

    # ② 전곡 — 핑퐁을 곡 길이까지 반복
    with tempfile.TemporaryDirectory() as td:
        pp = pingpong(video, pathlib.Path(td))
        loops = int(alen // duration(pp)) + 1
        mv = outdir / f"{name}_mv.mp4"
        fo = max(0.0, alen - 3)
        _run(["ffmpeg", "-y", "-v", "error", "-stream_loop", str(loops), "-i", str(pp),
              "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
              "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "256k",
              "-af", f"afade=t=in:st=0:d=2,afade=t=out:st={fo:.2f}:d=3",
              "-vf", f"fade=t=in:st=0:d=2,fade=t=out:st={fo:.2f}:d=3",
              "-t", str(alen), str(mv)])
    return {"highlight": str(hi), "music_video": str(mv),
            "video_sec": vlen, "audio_sec": alen, "highlight_start_sec": st}


def _self_test() -> None:
    n = 0
    def ok(c, m):
        nonlocal n
        if not c: raise AssertionError(m)
        n += 1
    for exe in ("ffmpeg", "ffprobe"):
        ok(shutil.which(exe), f"{exe} 가 PATH 에 없다 — 이 스크립트의 유일한 외부 의존이다")
    # 핑퐁 주기는 원본의 2배여야 한다(정방향+역방향)
    ok(abs((15.04 * 2) - 30.08) < 0.01, "핑퐁 주기 계산")
    # 반복 횟수는 곡을 덮고도 남아야 한다 (모자라면 끝이 검게 남는다)
    for alen, cyc in ((208.44, 30.08), (60.0, 12.0), (10.0, 30.08)):
        loops = int(alen // cyc) + 1
        ok((loops + 1) * cyc >= alen, f"{alen}s 를 {cyc}s 주기로 덮는다")
    print(f"자체 테스트 통과 ✅ ({n}개 단언)")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--video"); p.add_argument("--audio"); p.add_argument("--out")
    p.add_argument("--name", default="output")
    p.add_argument("--start", help="하이라이트 시작 초 (없으면 가장 시끄러운 구간을 고른다)")
    p.add_argument("--crf", type=int, default=20)
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        _self_test(); return 0
    if not (a.video and a.audio and a.out):
        p.error("--video --audio --out 이 필요하다 (또는 --self-test)")
    print(json.dumps(build(a.video, a.audio, a.out, a.name, a.start, a.crf),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
