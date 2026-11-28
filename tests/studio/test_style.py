import re
import subprocess
from pathlib import Path

from lyra import config
from lyra.studio import style
from lyra.studio.models import ClipInfo, Segment, TextLine, Variant

from .media import make_clip


def _clip(w, h, rotation=0):
    return ClipInfo(Path("a.mp4"), "a.mp4", 5.0, 30.0, w, h, rotation, True)


def _variant():
    segs = [
        Segment("a.mp4", 0, 3, text=[TextLine("First line", 0.5, 2.0, "visual")]),
        Segment("b.mp4", 0, 3, text=[TextLine("Second", 1.0, 2.5, "visual")]),
    ]
    return Variant("angle", "Stop scrolling", segs, "cap", [])


def _styles(ass):
    out = {}
    fmt = None
    for line in ass.splitlines():
        if line.startswith("Format:") and "Fontname" in line:
            fmt = [c.strip() for c in line[len("Format:"):].split(",")]
        elif line.startswith("Style:"):
            vals = [c.strip() for c in line[len("Style:"):].split(",")]
            out[vals[0]] = dict(zip(fmt, vals))
    return out


def _dialogues(ass):
    """text (override tags stripped) -> (start, end, style)"""
    out = {}
    for l in ass.splitlines():
        if l.startswith("Dialogue:"):
            p = l.split(",", 9)
            out[re.sub(r"^\{[^{}]*\}", "", p[9])] = (p[1], p[2], p[3])
    return out


def test_escape_ass_keeps_text_literal():
    out = style.escape_ass("Hi {x}, a\\b: it's")
    assert r"\{x\}" in out
    assert "it's" in out
    assert not re.search(r"(?<!\\)[{}]", out)
    assert "\u2216" in out and "\\b" not in out
    assert style.escape_ass("a\\Nb") == "a\u2216Nb"
    assert style.escape_ass("a\nb") == r"a\Nb"


def test_wrap_two_lines_max():
    out = style.wrap("Stop wasting money on cheap chargers today")
    assert out.count(r"\N") == 1
    assert all(len(p) <= 22 for p in out.split(r"\N"))
    assert r"\N" not in style.wrap("short text")
    assert style.wrap("a" * 30) == "a" * 30


def test_build_ass_times_offset_by_segment_start():
    d = _dialogues(style.build_ass(_variant(), [3.0, 6.0]))
    assert d["First line"][0] == "0:00:03.50"
    assert d["Second"][0] == "0:00:07.00"
    assert d["Stop scrolling"][:2] == ("0:00:00.00", "0:00:01.80")


def test_build_ass_fades_and_styles():
    ass = style.build_ass(_variant(), [0.0, 3.0])
    assert r"\fad(200,200)" in ass and r"\fad(150,150)" in ass
    d = _dialogues(ass)
    assert d["Stop scrolling"][2] == "Hook" and d["First line"][2] == "Line"


def test_build_ass_margins_inside_safe_area():
    st = _styles(style.build_ass(_variant(), [0.0, 3.0]))
    for s in st.values():
        assert int(s["MarginL"]) >= 90
        assert int(s["MarginR"]) >= 150
    assert int(st["Line"]["MarginV"]) >= 560
    assert int(st["Hook"]["MarginV"]) >= 260


def test_build_ass_uses_one_font_white():
    st = _styles(style.build_ass(_variant(), [0.0, 3.0]))
    assert set(st) == {"Hook", "Line"}
    for s in st.values():
        assert s["Fontname"] == "Montserrat"
        assert s["PrimaryColour"] == "&H00FFFFFF"
    assert st["Hook"]["Fontsize"] == "88" and st["Line"]["Fontsize"] == "64"


def test_fit_vertical_landscape_uses_blur_pad():
    f = style.fit_vertical(_clip(1920, 1080))
    assert "boxblur=30" in f and "overlay" in f


def test_fit_vertical_portrait_has_no_blur():
    assert "boxblur" not in style.fit_vertical(_clip(1080, 1920))
    assert "boxblur" not in style.fit_vertical(_clip(1920, 1080, rotation=90))


def test_fixed_filters():
    assert style.slow_mo() == "setpts=2.0*PTS"
    assert style.grade().startswith("eq=contrast=1.06")
    assert "vidstabdetect=shakiness=5:result=" in style.stabilize_detect(Path("x.trf"))
    assert "vidstabtransform=input=" in style.stabilize_apply(Path("x.trf"))


def test_filters_run_in_ffmpeg(ffmpeg_available, tmp_path):
    for w, h in ((1920, 1080), (1080, 1920)):
        clip = make_clip(tmp_path / f"c{w}.mp4", 1, w, h, 30)
        chain = ",".join([style.fit_vertical(_clip(w, h)), style.grade(), style.push_in(1.0)])
        r = subprocess.run([config.FFMPEG, "-v", "error", "-i", str(clip), "-vf", chain,
                            "-f", "null", "-"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_build_ass_hostile_text_is_literal():
    hostile = "It's 50% off: {wow}, a\\b"
    v = Variant("a", hostile, [Segment("a.mp4", 0, 3)], "c", [])
    text = [l for l in style.build_ass(v, [0.0]).splitlines() if l.startswith("Dialogue:")][0]
    body = text.split(",", 9)[9]
    assert r"\{wow\}" in body and "\u2216" in body
    assert not re.search(r"(?<!\\)[{}]", re.sub(r"^\{[^{}]*\}", "", body))
    assert body.startswith(r"{\fad(200,200)}")


def test_ass_text_stays_inside_safe_area(ffmpeg_available, tmp_path):
    segs = [Segment("a.mp4", 0, 3, text=[TextLine("MMMMMM WWWWWW MMMMM", 0.2, 2.0, "visual")])]
    v = Variant("a", "WIDE MOUTH WOMEN WOW", segs, "c", [])
    ass = tmp_path / "t.ass"
    ass.write_text(style.build_ass(v, [0.0]), encoding="utf-8")
    fonts = style.FONT_FILE.parent
    # hook shows 0-1.8s, line 0.2-2.0s: both visible at t=1.0
    r = subprocess.run(
        [config.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:d=2:r=30",
         "-vf", f"subtitles={ass.name}:fontsdir={fonts}", "-ss", "1.0", "-frames:v", "1",
         "-pix_fmt", "gray", "-f", "rawvideo", "-"],
        capture_output=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    data = r.stdout
    assert len(data) == 1080 * 1920
    assert max(data) > 128  # text was actually drawn
    for y in range(1920):
        row = data[y * 1080:(y + 1) * 1080]
        assert max(row[930:]) <= 128, f"text in right margin at row {y}"
        assert max(row[:90]) <= 128, f"text in left margin at row {y}"


# --- HDR to SDR (final review I6 / R18) ----------------------------------------------------------
def test_to_sdr_tonemaps_hdr_with_zscale():
    f = style.to_sdr("arib-std-b67", zscale=True)
    assert f.startswith("zscale=tin=arib-std-b67:pin=bt2020:min=bt2020nc:t=linear")
    assert "tonemap=tonemap=hable" in f and f.endswith("format=yuv420p")


def test_to_sdr_wide_gamut_sdr_converts_without_tonemap():
    f = style.to_sdr("bt2020-10", zscale=True)
    assert "tonemap" not in f and "t=bt709:p=bt709:m=bt709" in f


def test_to_sdr_fallback_without_zscale():
    assert style.to_sdr("smpte2084", zscale=False) == "colorspace=all=bt709:iall=bt2020:format=yuv420p"
