import subprocess
import sys
from pathlib import Path

import pytest

from lyra.studio import analyze, proc, render
from lyra.studio.models import ClipInfo, Segment


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, stdout=b"{}", stderr=b"")


def test_run_hides_console_window_on_windows(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(proc.subprocess, "run", rec)
    monkeypatch.setattr(proc.os, "name", "nt")
    proc.run(["ffmpeg", "-version"], timeout=5)
    kw = rec.calls[0][1]
    assert kw["creationflags"] == 0x08000000  # CREATE_NO_WINDOW
    assert kw["timeout"] == 5 and kw["check"] is True and kw["capture_output"] is True


def test_run_no_flag_elsewhere(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(proc.subprocess, "run", rec)
    monkeypatch.setattr(proc.os, "name", "posix")
    proc.run(["ffmpeg", "-version"], timeout=5, cwd=Path("."))
    assert "creationflags" not in rec.calls[0][1]
    assert rec.calls[0][1]["cwd"] == Path(".")


def test_run_timeout_raises_clear_runtime_error():
    with pytest.raises(proc.ProcTimeout) as e:
        proc.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.3)
    assert isinstance(e.value, RuntimeError)
    assert "timed out after 0.3 s" in str(e.value)


def _clip(tmp_path):
    return ClipInfo(tmp_path / "c.mp4", "c.mp4", 10.0, 30.0, 1080, 1920, 0, True)


def test_ffmpeg_callers_use_helper_with_timeouts(monkeypatch, tmp_path):
    seen = []

    def fake_run(cmd, cwd=None, timeout=None, text=False):
        seen.append((Path(str(cmd[0])).name, cmd, timeout))
        out = "{\"streams\": [{\"codec_type\": \"video\", \"width\": 1080, \"height\": 1920, \"duration\": \"3\"}]}"
        return subprocess.CompletedProcess(cmd, 0, stdout=out.encode(), stderr=b"")

    monkeypatch.setattr(proc, "run", fake_run)
    monkeypatch.setattr(render, "has_vidstab", lambda: True)
    analyze.probe(tmp_path / "c.mp4")
    assert seen[-1][2] == 60
    analyze.keyframes(_clip(tmp_path), tmp_path / "frames", max_frames=2)
    assert [t for _, _, t in seen[-2:]] == [60, 60]
    seen.clear()
    render.render_segment(Segment("c.mp4", 0, 2), _clip(tmp_path), tmp_path / "s.mp4", tmp_path / "w")
    assert len(seen) == 2 and all(t == 900 for _, _, t in seen)


def test_probe_timeout_goes_to_retry_not_skip(monkeypatch, tmp_path):
    def hang(cmd, cwd=None, timeout=None, text=False):
        raise proc.ProcTimeout("ffprobe timed out after 60 s")

    monkeypatch.setattr(proc, "run", hang)
    with pytest.raises(RuntimeError):  # not ValueError, which would only skip the clip
        analyze.probe(tmp_path / "c.mp4")
    with pytest.raises(RuntimeError):
        render.render_segment(Segment("c.mp4", 0, 2), _clip(tmp_path), tmp_path / "s.mp4", tmp_path / "w")
