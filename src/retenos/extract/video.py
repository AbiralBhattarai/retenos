"""Online videos: captions fetched with yt-dlp, split into timestamped units."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass

from retenos.errors import RetenosError
from retenos.models import DocumentIndex, TocEntry, UnitInfo

# Videos without chapters are split into chunks of this many seconds.
CHUNK_SECONDS = 120


@dataclass(frozen=True)
class Cue:
    start: float
    text: str


@dataclass
class VideoTranscript:
    url: str
    title: str
    duration: float
    index: DocumentIndex
    texts: list[str]


def format_timestamp(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_timestamp(value: str) -> float | None:
    """'12:30' or '1:02:03' or '750s' to seconds; None if it is not a timestamp."""
    value = value.strip().lower().removesuffix("s")
    if re.fullmatch(r"\d+(:\d{1,2}){1,2}", value):
        total = 0
        for part in value.split(":"):
            total = total * 60 + int(part)
        return float(total)
    return None


def link_at(url: str, seconds: float) -> str:
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={int(seconds)}s"


def parse_json3(raw: str) -> list[Cue]:
    data = json.loads(raw)
    cues = []
    for event in data.get("events", []):
        text = "".join(seg.get("utf8", "") for seg in event.get("segs") or [])
        text = " ".join(text.split())
        if text:
            cues.append(Cue(event.get("tStartMs", 0) / 1000, text))
    return cues


_VTT_TIME = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})\s+-->")
_TAGS = re.compile(r"<[^>]+>")


def parse_vtt(raw: str) -> list[Cue]:
    cues: list[Cue] = []
    seen_last = ""
    for block in re.split(r"\n\s*\n", raw.replace("\r\n", "\n")):
        lines = block.strip().split("\n")
        for i, line in enumerate(lines):
            match = _VTT_TIME.search(line)
            if not match:
                continue
            h, m, s, ms = match.groups()
            start = int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
            text = " ".join(html.unescape(_TAGS.sub("", t)).strip() for t in lines[i + 1 :])
            text = " ".join(text.split())
            # Auto captions repeat the previous line; keep only the new part.
            if seen_last and text.startswith(seen_last):
                text = text[len(seen_last) :].strip()
            if text:
                cues.append(Cue(start, text))
                seen_last = text
            break
    return cues


def group_cues(
    cues: list[Cue], duration: float, chapters: list[dict] | None
) -> tuple[list[UnitInfo], list[str], list[TocEntry]]:
    """Group cues into chapter units, or fixed-size chunks when there are no chapters."""
    if chapters:
        bounds = [(float(c.get("start_time") or 0), str(c.get("title") or "")) for c in chapters]
    else:
        end = max(duration, cues[-1].start if cues else 0)
        bounds = [(float(t), "") for t in range(0, int(end) + 1, CHUNK_SECONDS)] or [(0.0, "")]
    units, texts, toc = [], [], []
    for i, (start, title) in enumerate(bounds):
        stop = bounds[i + 1][0] if i + 1 < len(bounds) else float("inf")
        text = " ".join(c.text for c in cues if start <= c.start < stop)
        units.append(UnitInfo(i, format_timestamp(start), title))
        texts.append(text)
        if title:
            toc.append(TocEntry(title, i))
    return units, texts, toc


def _pick_track(tracks: dict, language: str) -> tuple[str, str] | None:
    """Return (format, url) for the best caption track in the wanted language."""
    keys = [k for k in tracks if k == language or k.startswith(f"{language}-")]
    keys += [k for k in tracks if k.split("-")[0] == language and k not in keys]
    for key in keys:
        formats = {f.get("ext"): f.get("url") for f in tracks[key]}
        for ext in ("json3", "vtt"):
            if formats.get(ext):
                return ext, formats[ext]
    return None


def fetch_transcript(url: str, language: str = "en") -> VideoTranscript:
    try:
        import yt_dlp
    except ImportError as exc:  # pragma: no cover - dependency is required
        raise RetenosError("yt-dlp is required for videos: pip install yt-dlp") from exc

    opts = {"skip_download": True, "quiet": True, "no_warnings": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except Exception as exc:
            raise RetenosError(f"Could not load the video: {exc}") from exc
        original = (info.get("language") or "").split("-")[0]
        track = None
        for lang in dict.fromkeys([language, original, "en"]):
            if not lang:
                continue
            track = _pick_track(info.get("subtitles") or {}, lang) or _pick_track(
                info.get("automatic_captions") or {}, lang
            )
            if track:
                break
        if track is None:
            raise RetenosError(
                "This video has no captions Retenos can read. Videos without captions are not "
                "supported yet."
            )
        fmt, track_url = track
        raw = ydl.urlopen(track_url).read().decode("utf-8", errors="replace")

    cues = parse_json3(raw) if fmt == "json3" else parse_vtt(raw)
    if not cues:
        raise RetenosError("The video's captions are empty.")
    duration = float(info.get("duration") or 0)
    units, texts, toc = group_cues(cues, duration, info.get("chapters"))
    canonical = info.get("webpage_url") or url
    title = info.get("title") or canonical
    return VideoTranscript(
        url=canonical,
        title=title,
        duration=duration,
        index=DocumentIndex("video", title, units, toc),
        texts=texts,
    )
