import subprocess

import pytest

from lyra import config
from lyra.studio import render
from lyra.studio.analyze import probe
from lyra.studio.models import Segment, TextLine, Variant

from .media import make_clip


def _variant(segments, transitions=(), hook="Hook line"):
    return Variant("a", hook, segments, "cap", [], list(transitions))


def _avg_color(video, t, region):
    """Average RGB of region=(x, y, w, h) of the frame at time t."""
    x, y, w, h = region
    out = subprocess.run(
        [config.FFMPEG, "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1",
         "-vf", f"scale=1080:1920,crop={w}:{h}:{x}:{y},scale=1:1,format=rgb24",
         "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    return tuple(out[:3])


def _dist(a, b):
    return sum(abs(p - q) for p, q in zip(a, b))


def test_render_variant_output_format(ffmpeg_available, tmp_path):
    land = make_clip(tmp_path / "land.mp4", 5, 1280, 720, 30)
    fast = make_clip(tmp_path / "fast.mp4", 5, 720, 1280, 60)
    mute = make_clip(tmp_path / "mute.mp4", 5, 720, 1280, 30, audio=False)
    clips = {p.name: probe(p) for p in (land, fast, mute)}
    segs = [
        Segment("land.mp4", 0, 5, "push_in", [TextLine("Looks great", 1, 3, "visual")]),
        Segment("fast.mp4", 1, 3, "slow_mo", [TextLine("So smooth", 0.5, 2.5, "visual")]),
        Segment("mute.mp4", 0, 5, "none"),
    ]
    v = _variant(segs, transitions=[0])
    out = render.render_variant(v, clips, tmp_path / "out.mp4", tmp_path / "work")
    info = probe(out)
    assert (info.width, info.height) == (1080, 1920)
    assert info.fps == pytest.approx(30, abs=0.1)
    assert info.has_audio
    assert info.duration == pytest.approx(v.duration - 0.25, abs=0.3)


def test_render_rotated_phone_clip_is_upright(ffmpeg_available, tmp_path):
    src = make_clip(tmp_path / "rot.mp4", 3, 1920, 1080, 30, rotate=90)
    info = probe(src)
    assert info.rotation % 180 == 90
    v = _variant([Segment("rot.mp4", 0, 3)], hook="Hi")
    out = render.render_variant(v, {"rot.mp4": info}, tmp_path / "out.mp4", tmp_path / "work")
    o = probe(out)
    assert (o.width, o.height) == (1080, 1920)
    # Source as displayed (autorotated), same frame time.
    corners = {"tl": (0, 300), "tr": (980, 300), "bl": (0, 1500), "br": (980, 1500)}
    ref = {k: _avg_color(src, 1.0, (x, y, 100, 100)) for k, (x, y) in corners.items()}
    got = _avg_color(out, 1.0, (0, 300, 100, 100))  # grade shifts colors slightly
    nearest = min(ref, key=lambda k: _dist(got, ref[k]))
    assert nearest in ("tl", "tr"), (got, ref)  # top is magenta, bottom green


def test_render_paths_with_unicode_product_dir(ffmpeg_available, tmp_path):
    d = tmp_path / "Señorita's 🔥"
    d.mkdir()
    src = make_clip(d / "clip one.mp4", 3, 1280, 720, 30)
    v = _variant([Segment(src.name, 0, 3, "none", [TextLine("Nice", 0.5, 2, "visual")])])
    out = render.render_variant(v, {src.name: probe(src)}, d / "v1.mp4", d / "work")
    assert out.exists() and probe(out).width == 1080


def test_render_text_with_special_chars(ffmpeg_available, tmp_path):
    src = make_clip(tmp_path / "c.mp4", 3, 720, 1280, 30)
    v = _variant([Segment("c.mp4", 0, 3, "none", [TextLine("It's 50% off: {wow}", 0.5, 2.5, "visual")])],
                 hook="It's [here]; a, b: c")
    out = render.render_variant(v, {"c.mp4": probe(src)}, tmp_path / "o.mp4", tmp_path / "work")
    assert probe(out).height == 1920


def test_render_font_dir_with_special_chars(ffmpeg_available, tmp_path, monkeypatch):
    import shutil

    from lyra.studio import style
    fd = tmp_path / "fo:nt's dir"
    fd.mkdir()
    font = fd / style.FONT_FILE.name
    shutil.copy(style.FONT_FILE, font)
    monkeypatch.setattr(style, "FONT_FILE", font)
    src = make_clip(tmp_path / "c.mp4", 2, 720, 1280, 30)
    v = _variant([Segment("c.mp4", 0, 2, "none", [TextLine("Hello there", 0.3, 1.7, "visual")])])
    out = render.render_variant(v, {"c.mp4": probe(src)}, tmp_path / "o.mp4", tmp_path / "work")
    assert probe(out).height == 1920


# --- Phone HDR clips come out as SDR BT.709 (final review I6 / R18) ------------------------------
def _color_tags(video):
    import json
    out = subprocess.run([config.FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json",
                          str(video)], check=True, capture_output=True).stdout
    s = json.loads(out)["streams"][0]
    return s["pix_fmt"], s.get("color_transfer"), s.get("color_primaries")


@pytest.mark.parametrize("zscale", [True, False])
def test_render_segment_hlg_clip_is_sdr_bt709(ffmpeg_available, tmp_path, monkeypatch, caplog, zscale):
    src = make_clip(tmp_path / "hlg.mov", 2, 360, 640, 30, hdr=("arib-std-b67", "bt2020"))
    clip = probe(src)
    monkeypatch.setattr(render, "has_zscale", lambda: zscale)
    out = render.render_segment(Segment(clip.name, 0, 1.5), clip, tmp_path / "seg.mp4", tmp_path / "w")
    assert _color_tags(out) == ("yuv420p", "bt709", "bt709")
    warned = any("tone" in r.getMessage().lower() for r in caplog.records)
    assert warned is (not zscale)
