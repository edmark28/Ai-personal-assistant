import pytest

from lyra.studio import analyze
from tests.studio.media import make_clip


@pytest.fixture
def clip(tmp_path, ffmpeg_available):
    def _make(name="c.mp4", **kw):
        return analyze.probe(make_clip(tmp_path / name, **kw))
    return _make


def test_probe_reads_basic_fields(clip):
    info = clip(seconds=3, w=720, h=1280, fps=60)
    assert abs(info.duration - 3.0) <= 0.1
    assert info.fps == 60
    assert info.has_audio
    assert info.is_vertical
    assert info.name == "c.mp4"


def test_probe_detects_no_audio(clip):
    assert clip(seconds=1, w=320, h=568, fps=30, audio=False).has_audio is False


def test_probe_landscape_rotated_is_vertical(clip):
    info = clip(seconds=1, w=1280, h=720, fps=30, rotate=90)
    assert info.rotation in (90, 270)
    assert info.is_vertical


def test_keyframes_count_and_cap(clip, tmp_path):
    long = clip("long.mp4", seconds=20, w=320, h=568, fps=10)
    frames = analyze.keyframes(long, tmp_path / "k1")
    assert len(frames) == 8
    assert all(p.exists() and p.stat().st_size > 0 for _, p in frames)
    short = clip("short.mp4", seconds=1, w=320, h=568, fps=10)
    frames = analyze.keyframes(short, tmp_path / "k2")
    assert len(frames) == 1 and frames[0][1].exists()


def test_keyframes_are_upright_for_rotated_clip(clip, tmp_path):
    from PIL import Image
    info = clip(seconds=2, w=568, h=320, fps=10, rotate=90)
    (_, p), = analyze.keyframes(info, tmp_path / "k", every=5)
    w, h = Image.open(p).size
    assert h > w


def test_probe_rejects_non_video(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello")
    with pytest.raises(ValueError):
        analyze.probe(f)


# --- Phone HDR / 10-bit BT.2020 detection (final review I6 / R18) --------------------------------
@pytest.mark.parametrize("hdr, want", [(("arib-std-b67", "bt2020"), "arib-std-b67"),
                                       (("smpte2084", "bt2020"), "smpte2084"),
                                       (("bt2020-10", "bt2020"), "bt2020-10"),
                                       (None, "")])
def test_probe_detects_hdr_transfer(clip, hdr, want):
    assert clip(seconds=1, w=320, h=568, fps=30, hdr=hdr).hdr_transfer == want
