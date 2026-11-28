"""ffmpeg renderer: per-segment intermediates, join with dissolves, burn text."""
import logging
import shutil
import subprocess
from pathlib import Path

from .. import config
from . import proc, style
from .analyze import has_vidstab, has_zscale
from .models import ClipInfo, Segment, Variant

log = logging.getLogger("lyra.studio")

XFADE = 0.25
_INTERMEDIATE = ["-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2"]


def _run(cmd: list, cwd: Path) -> None:
    """Run ffmpeg with cwd=work so filter-string paths can be bare slug names.

    A hang raises proc.ProcTimeout (a RuntimeError), so the product is retried like any other render failure.
    """
    try:
        proc.run(cmd, cwd=cwd, timeout=proc.RENDER_TIMEOUT)
    except subprocess.CalledProcessError as e:
        tail = e.stderr.decode(errors="replace").strip()[-1500:]
        raise RuntimeError(f"ffmpeg failed: {tail}") from e


def render_segment(seg: Segment, clip: ClipInfo, out: Path, work: Path) -> Path:
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out = Path(out).resolve()
    src = Path(clip.path).resolve()
    trim = ["-ss", f"{seg.t_in:.3f}", "-t", f"{seg.t_out - seg.t_in:.3f}"]
    dur = seg.out_duration

    chain = []
    if clip.hdr_transfer:
        zscale = has_zscale()
        if not zscale:
            log.warning("studio: %s is HDR (%s) but this ffmpeg has no zscale filter, so it is converted "
                        "without tone mapping; colors may look flat", clip.name, clip.hdr_transfer)
        chain.append(style.to_sdr(clip.hdr_transfer, zscale))
    if has_vidstab():
        trf = Path(f"{out.stem}.trf")  # relative to cwd=work
        _run([config.FFMPEG, "-y", "-v", "error", *trim, "-i", src,
              "-vf", style.stabilize_detect(trf), "-an", "-f", "null", "-"], work)
        chain.append(style.stabilize_apply(trf))
    chain.append(style.fit_vertical(clip))  # landscape fragment: unlabeled output, comma-joinable
    chain.append(style.grade())
    if seg.effect == "push_in":
        chain.append("setpts=PTS-STARTPTS")
        chain.append(style.push_in(dur))
    elif seg.effect == "slow_mo":
        chain.append("setpts=PTS-STARTPTS")
        chain.append(style.slow_mo())
    chain += [f"fps={style.FPS}", "format=yuv420p", "setsar=1"]
    vf = ",".join(chain)

    cmd = [config.FFMPEG, "-y", "-v", "error", *trim, "-i", src]
    use_audio = clip.has_audio and seg.effect != "slow_mo"
    if use_audio:
        af = "aformat=sample_rates=44100:channel_layouts=stereo,volume=0.3,apad"
        cmd += ["-vf", vf, "-af", af, "-map", "0:v:0", "-map", "0:a:0"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-vf", vf, "-map", "0:v:0", "-map", "1:a:0"]
    cmd += ["-t", f"{dur:.3f}", *_INTERMEDIATE, out]
    _run(cmd, work)
    return out


def _join_graph(durations: list[float], transitions: set[int], ass_name: str) -> tuple[str, list[float]]:
    """Filter graph joining N inputs; returns (graph, segment start times in output)."""
    parts = []
    for i in range(len(durations)):
        parts.append(f"[{i}:v]fps={style.FPS},settb=AVTB,format=yuv420p,setsar=1[v{i}]")
        parts.append(f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]")
    starts = [0.0]
    cur_len = durations[0]
    v, a = "v0", "a0"
    for i in range(1, len(durations)):
        nv, na = f"vj{i}", f"aj{i}"
        if (i - 1) in transitions:
            parts.append(f"[{v}][v{i}]xfade=transition=fade:duration={XFADE}:"
                         f"offset={cur_len - XFADE:.3f}[{nv}]")
            parts.append(f"[{a}][a{i}]acrossfade=d={XFADE}[{na}]")
            starts.append(cur_len - XFADE)
            cur_len += durations[i] - XFADE
        else:
            parts.append(f"[{v}][{a}][v{i}][a{i}]concat=n=2:v=1:a=1[{nv}][{na}]")
            starts.append(cur_len)
            cur_len += durations[i]
        v, a = nv, na
    parts.append(f"[{v}]subtitles={ass_name}:fontsdir=fonts[vout]")
    parts.append(f"[{a}]anull[aout]")
    return ";".join(parts), starts


def render_variant(variant: Variant, clips: dict[str, ClipInfo], out: Path, work: Path) -> Path:
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    # Fonts are copied under work/ so no repo path ever enters a filter string.
    (work / "fonts").mkdir(exist_ok=True)
    shutil.copy2(style.FONT_FILE, work / "fonts" / style.FONT_FILE.name)
    seg_files = [render_segment(seg, clips[seg.clip], work / f"seg-{i:02d}.mp4", work)
                 for i, seg in enumerate(variant.segments)]
    durations = [s.out_duration for s in variant.segments]
    ass_name = f"{out.stem if out.stem.isascii() else 'v'}-sub.ass".replace(" ", "-")
    ass_name = "v1.ass" if not ass_name.replace("-", "").replace(".", "").isalnum() else ass_name
    graph, starts = _join_graph(durations, set(variant.transitions), ass_name)
    (work / ass_name).write_text(style.build_ass(variant, starts), encoding="utf-8")

    cmd = [config.FFMPEG, "-y", "-v", "error"]
    for f in seg_files:
        cmd += ["-i", f]
    cmd += ["-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", str(style.FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
            "-movflags", "+faststart", out]
    _run(cmd, work)
    return out
