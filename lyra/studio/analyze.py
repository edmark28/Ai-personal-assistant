"""Clip analysis: ffprobe metadata and keyframe extraction."""
import json
import subprocess
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from .. import config
from .models import ClipInfo


def _rotation(stream: dict) -> int:
    value = stream.get("tags", {}).get("rotate")
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            value = side["rotation"]
    try:
        return int(round(float(value))) % 360 if value is not None else 0
    except (TypeError, ValueError):
        return 0


def _fps(stream: dict) -> float:
    try:
        return float(Fraction(stream.get("avg_frame_rate", "0/1")))
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe(path: Path) -> ClipInfo:
    path = Path(path)
    try:
        out = subprocess.run(
            [config.FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
            check=True, capture_output=True).stdout
    except subprocess.CalledProcessError as e:
        raise ValueError(f"cannot probe {path.name}: {e.stderr.decode(errors='replace').strip()}") from e
    data = json.loads(out or b"{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"no video stream in {path.name}")
    duration = video.get("duration") or data.get("format", {}).get("duration") or 0
    return ClipInfo(
        path=path, name=path.name, duration=float(duration), fps=_fps(video),
        width=int(video["width"]), height=int(video["height"]),
        rotation=_rotation(video),
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )


def keyframes(clip: ClipInfo, out_dir: Path, every: float = 2.0, max_frames: int = 8,
              width: int = 512) -> list[tuple[float, Path]]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = max(1, min(max_frames, int(clip.duration // every)))
    result = []
    for i in range(n):
        t = round(min(i * every + every / 2, max(clip.duration - 0.1, 0.0)), 3)
        dest = out_dir / f"{clip.path.stem}_{i:02d}.jpg"
        subprocess.run(
            [config.FFMPEG, "-y", "-v", "error", "-ss", str(t), "-i", str(clip.path),
             "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", str(dest)],
            check=True, capture_output=True)
        result.append((t, dest))
    return result


@lru_cache(maxsize=1)
def has_vidstab() -> bool:
    try:
        out = subprocess.run([config.FFMPEG, "-hide_banner", "-filters"],
                             check=True, capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return False
    return "vidstabdetect" in out
