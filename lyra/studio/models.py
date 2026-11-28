"""Data models for Lyra Studio edit plans."""
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path


def slugify(name: str) -> str:
    """ASCII-safe, lowercase, '-' separated, max 60 chars; never empty."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    text = text.lower().replace("'", "").replace("’", "")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60].strip("-")
    return text or "product"


@dataclass
class ClipInfo:
    path: Path
    name: str
    duration: float
    fps: float
    width: int
    height: int
    rotation: int
    has_audio: bool
    hdr_transfer: str = ""  # "" for SDR; else the source transfer (smpte2084, arib-std-b67, bt2020-10)

    @property
    def is_vertical(self) -> bool:
        w, h = (self.height, self.width) if self.rotation % 180 == 90 else (self.width, self.height)
        return h > w


@dataclass
class TextLine:
    text: str
    start: float  # relative to the segment
    end: float
    source: str  # a notes line, or "visual"


@dataclass
class Segment:
    clip: str
    t_in: float
    t_out: float
    effect: str = "none"  # none | push_in | slow_mo
    text: list[TextLine] = field(default_factory=list)

    @property
    def out_duration(self) -> float:
        d = self.t_out - self.t_in
        return d * 2 if self.effect == "slow_mo" else d


@dataclass
class Variant:
    angle: str
    hook: str
    segments: list[Segment]
    caption: str
    hashtags: list[str]
    transitions: list[int] = field(default_factory=list)  # segment boundaries with a soft dissolve

    @property
    def duration(self) -> float:
        return sum(s.out_duration for s in self.segments)


@dataclass
class EditPlan:
    product: str
    variants: list[Variant]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "EditPlan":
        variants = []
        for v in d["variants"]:
            segs = [
                Segment(s["clip"], s["t_in"], s["t_out"], s.get("effect", "none"),
                        [TextLine(**t) for t in s.get("text", [])])
                for s in v["segments"]
            ]
            variants.append(Variant(v["angle"], v["hook"], segs, v["caption"],
                                    list(v.get("hashtags", [])), list(v.get("transitions", []))))
        return cls(d["product"], variants)
