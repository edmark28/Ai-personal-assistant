"""Synthetic clip generator for studio tests."""
import subprocess
from pathlib import Path

from lyra import config


def make_clip(path, seconds, w, h, fps, audio=True, rotate=0, hdr=None) -> Path:
    """Synthetic test clip. hdr=(transfer, primaries) makes a 10-bit clip tagged like phone HDR footage,
    e.g. ("arib-std-b67", "bt2020") for iPhone HLG."""
    path = Path(path)
    cmd = [config.FFMPEG, "-y", "-v", "error",
           "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate={fps}:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p10le" if hdr else "yuv420p", "-preset", "ultrafast"]
    if hdr:
        cmd += ["-color_trc", hdr[0], "-color_primaries", hdr[1], "-colorspace", "bt2020nc"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    target = path.with_name(path.stem + "_raw" + path.suffix) if rotate else path
    subprocess.run(cmd + [str(target)], check=True, capture_output=True)
    if rotate:
        subprocess.run([config.FFMPEG, "-y", "-v", "error", "-display_rotation", str(rotate),
                        "-i", str(target), "-c", "copy", str(path)],
                       check=True, capture_output=True)
        target.unlink()
    return path
