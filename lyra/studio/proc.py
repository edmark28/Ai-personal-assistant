"""The one place Studio starts ffmpeg/ffprobe: no console windows on Windows, and every call has a timeout."""
import os
import subprocess
from pathlib import Path

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
PROBE_TIMEOUT = 60  # ffprobe and single-frame grabs
RENDER_TIMEOUT = 900  # one segment encode, or one variant join


class ProcTimeout(RuntimeError):
    """A hung ffmpeg/ffprobe; a RuntimeError so the product takes the normal retry path."""


def run(cmd: list, cwd: Path | None = None, timeout: float = RENDER_TIMEOUT,
        text: bool = False) -> subprocess.CompletedProcess:
    """subprocess.run(check=True, capture_output=True) with a timeout.

    Lyra runs under pythonw on Windows; without CREATE_NO_WINDOW each console program would flash its own window.
    """
    cmd = [str(c) for c in cmd]
    kw = {"cwd": cwd, "check": True, "capture_output": True, "timeout": timeout, "text": text}
    if os.name == "nt":
        kw["creationflags"] = CREATE_NO_WINDOW
    try:
        return subprocess.run(cmd, **kw)
    except subprocess.TimeoutExpired as e:
        raise ProcTimeout(f"{Path(cmd[0]).name} timed out after {timeout:g} s") from e
