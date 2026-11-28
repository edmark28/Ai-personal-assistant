"""Visual style building blocks: ffmpeg filter fragments and ASS subtitle text.

Pure string builders (no subprocess). Each filter is a comma-joinable fragment
without leading/trailing commas. `fit_vertical` for landscape clips is a small
graph (split/overlay with internal labels) whose final output is unlabeled, so
it must come FIRST in a chain; anything after it is joined with a comma.
"""
from pathlib import Path

from .. import config
from .models import ClipInfo, Variant

W, H, FPS = 1080, 1920, 30
SAFE = {"left": 90, "right": 150, "top": 260, "bottom": 560}
FONT_NAME = "Montserrat"
FONT_FILE = config.ASSETS_DIR / "fonts/Montserrat-Bold.ttf"

HOOK_END = 1.8
_WHITE = "&H00FFFFFF"


def grade() -> str:
    return ("eq=contrast=1.06:saturation=1.05:gamma=0.98,"
            "colorbalance=rm=0.03:bm=-0.03,"
            "curves=all='0/0 0.75/0.72 1/0.95',"
            "hqdn3d=1.5:1.5:6:6,"
            "unsharp=5:5:0.6")


def to_sdr(transfer: str, zscale: bool) -> str:
    """Convert HDR / 10-bit BT.2020 phone footage to 8-bit SDR BT.709 (comma-joinable, goes first in a chain).

    With zscale: PQ/HLG are linearised and tone-mapped (hable); BT.2020 SDR only changes primaries.
    Without zscale: a plain colorspace conversion (no tone mapping; HDR highlights will look flat).
    """
    if not zscale:
        return "colorspace=all=bt709:iall=bt2020:format=yuv420p"
    src = f"zscale=tin={transfer}:pin=bt2020:min=bt2020nc"
    if transfer not in ("smpte2084", "arib-std-b67"):
        return f"{src}:t=bt709:p=bt709:m=bt709:r=tv,format=yuv420p"
    return (f"{src}:t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")


def fit_vertical(clip: ClipInfo) -> str:
    """Fill 1080x1920. Rotation is applied by ffmpeg autorotate (left on)."""
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if clip.is_vertical:
        return f"{fill},setsar=1"
    return (f"split[bg][fg];"
            f"[bg]{fill},boxblur=30,eq=brightness=-0.15[b];"
            f"[fg]scale={W}:-2[f];"
            f"[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1")


def push_in(duration: float, amount: float = 0.05) -> str:
    """Smooth centered zoom 1.0 -> 1+amount over `duration` seconds.

    Uses the frame timestamp `t`, so the segment must start at pts 0
    (setpts=PTS-STARTPTS) before this filter.
    """
    zoom = f"(1+{amount}*min(t,{duration})/{duration})"
    return (f"scale=w='trunc({W}*{zoom}/2)*2':h='trunc({H}*{zoom}/2)*2':"
            f"eval=frame:flags=bicubic,crop={W}:{H}")


def slow_mo() -> str:
    return "setpts=2.0*PTS"


def _filter_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:")


def stabilize_detect(trf: Path) -> str:
    return f"vidstabdetect=shakiness=5:result={_filter_path(trf)}"


def stabilize_apply(trf: Path) -> str:
    return f"vidstabtransform=input={_filter_path(trf)}:smoothing=15:zoom=1"


def escape_ass(text: str) -> str:
    text = text.replace("\\", "\u2216").replace("{", r"\{").replace("}", r"\}")
    return text.replace("\r\n", "\n").replace("\n", r"\N")


def wrap(text: str, max_chars: int = 22) -> str:
    """Word-wrap into at most 2 lines joined with the ASS newline `\\N`."""
    words = text.split()
    if len(" ".join(words)) <= max_chars or len(words) < 2:
        return " ".join(words)
    best = min(range(1, len(words)),
               key=lambda i: max(len(" ".join(words[:i])), len(" ".join(words[i:]))))
    return " ".join(words[:best]) + r"\N" + " ".join(words[best:])


def _ts(seconds: float) -> str:
    cs = round(max(seconds, 0) * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _style(name: str, size: int, alignment: int, margin_v: int) -> str:
    # Shadow 3 in 60% black; no outline (BorderStyle 1, Outline 0).
    return (f"Style: {name},{FONT_NAME},{size},{_WHITE},{_WHITE},&H00000000,&H66000000,"
            f"-1,0,0,0,100,100,0,0,1,0,3,{alignment},{SAFE['left']},{SAFE['right']},{margin_v},1")


def build_ass(variant: Variant, segment_starts: list[float]) -> str:
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
        "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
        "Alignment,MarginL,MarginR,MarginV,Encoding",
        _style("Hook", 88, 8, SAFE["top"]),
        _style("Line", 64, 2, SAFE["bottom"]),
        "",
        "[Events]",
        "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]

    def dialogue(start: float, end: float, style: str, fade: int, text: str) -> str:
        return (f"Dialogue: 0,{_ts(start)},{_ts(end)},{style},,0,0,0,,"
                f"{{\\fad({fade},{fade})}}{_wrap_escaped(text)}")

    lines.append(dialogue(0.0, HOOK_END, "Hook", 200, variant.hook))
    for seg, seg_start in zip(variant.segments, segment_starts):
        for t in seg.text:
            lines.append(dialogue(seg_start + t.start, seg_start + t.end, "Line", 150, t.text))
    return "\n".join(lines) + "\n"


def _wrap_escaped(text: str) -> str:
    """Wrap first (on the raw text), then escape each line; join with ASS \\N."""
    return r"\N".join(escape_ass(part) for part in wrap(text).split(r"\N"))
