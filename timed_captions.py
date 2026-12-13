"""Approximate timed captions for Nūr scene narration.

Word timing is proportional to spoken word count, not speech recognition.
Every cue contains 3–7 words where possible and must be checked against audio.
"""
from __future__ import annotations

import math
import re
from pathlib import Path


def caption_chunks(text: str, minimum: int = 3, maximum: int = 7) -> list[str]:
    words = re.findall(r"\S+", str(text or "").strip())
    if not words:
        return []
    chunks=[]
    index=0
    while index < len(words):
        remaining=len(words)-index
        size=min(maximum,remaining)
        if remaining-size in (1,2):
            size-=3- (remaining-size)
        size=max(1,size)
        chunks.append(" ".join(words[index:index+size]))
        index+=size
    # Merge a final short chunk into its predecessor when that stays within 7.
    if len(chunks)>1 and len(chunks[-1].split())<minimum and len(chunks[-2].split())+len(chunks[-1].split())<=maximum:
        chunks[-2]+=" "+chunks.pop()
    return chunks


def _timestamp(seconds: float) -> str:
    millis=max(0,round(float(seconds)*1000))
    hours,millis=divmod(millis,3_600_000)
    minutes,millis=divmod(millis,60_000)
    seconds,millis=divmod(millis,1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def build_srt(text: str, duration: float) -> str:
    chunks=caption_chunks(text)
    if not chunks:
        raise ValueError("Cannot create captions for empty narration.")
    duration=float(duration)
    if duration<=0:
        raise ValueError("Caption duration must be positive.")
    weights=[max(1,len(chunk.split())) for chunk in chunks]
    total=sum(weights)
    cursor=0.0
    entries=[]
    for index,(chunk,weight) in enumerate(zip(chunks,weights),1):
        start=cursor
        cursor += duration*weight/total
        # SRT requires a positive interval even after rounding.
        if cursor<=start:
            cursor=start+0.01
        entries.append(f"{index}\n{_timestamp(start)} --> {_timestamp(cursor)}\n{chunk}\n")
    return "\n".join(entries)


def write_srt(text: str, duration: float, destination: str | Path) -> Path:
    path=Path(destination)
    path.write_text(build_srt(text,duration),encoding="utf-8")
    return path

def write_combined_srt(
    tracks, destination: str | Path
) -> Path:
    """Write the single combined scene/end-card caption track as UTF-8 SRT."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        build_combined_srt(tracks),
        encoding="utf-8",
    )
    return path


def build_production_caption_tracks(
    scenes, spoken_durations, end_card_text: str,
    end_card_spoken_duration: float, end_card_segment_duration: float,
    segment_padding: float = 0.6, transition_duration: float = 0.35,
):
    """Build ordered scene and end-card caption tracks from measured audio.

    The renderer concatenates audio sequentially. Segment padding extends the
    video scene after narration ends, but does not shift the next audio track.
    """
    if len(scenes) != len(spoken_durations):
        raise ValueError("Every scene must have one measured narration duration.")
    tracks = []
    padding = float(segment_padding)
    transition = float(transition_duration)
    if not math.isfinite(padding) or not math.isfinite(transition):
        raise ValueError("Scene padding and transition duration must be finite.")
    padding_after_transition = padding - transition
    if padding_after_transition < 0:
        raise ValueError("Scene padding must be at least as long as the transition.")
    for scene, spoken_duration in zip(scenes, spoken_durations):
        text = str(scene.get("voiceover") or "").strip()
        spoken = float(spoken_duration)
        if not text or not math.isfinite(spoken) or spoken <= 0:
            raise ValueError("Every scene requires narration and a finite positive audio duration.")
        tracks.append((text, spoken, spoken + padding_after_transition))
    end_text = str(end_card_text or "").strip()
    end_spoken = float(end_card_spoken_duration)
    end_segment = float(end_card_segment_duration)
    if (
        not end_text
        or not math.isfinite(end_spoken)
        or not math.isfinite(end_segment)
        or end_spoken <= 0
        or end_segment < end_spoken
    ):
        raise ValueError("The end card requires narration and finite valid segment durations.")
    tracks.append((end_text, end_spoken, end_segment))
    return tracks


def build_combined_srt(tracks) -> str:
    """Combine captions on the sequential audio timeline.

    Track durations must already account for video transition trims. The
    renderer concatenates the trimmed audio segments sequentially.
    """
    if not tracks:
        raise ValueError("At least one caption track is required.")
    cursor=0.0
    counter=1
    output=[]
    for text, spoken_duration, segment_duration in tracks:
        segment_length = float(segment_duration)
        if not math.isfinite(segment_length) or segment_length <= 0:
            raise ValueError("Caption track segment duration must be finite and positive.")
        raw = build_srt(text, spoken_duration)
        blocks=raw.strip().split("\n\n")
        for block in blocks:
            lines=block.splitlines()
            if len(lines)<3 or " --> " not in lines[1]:
                continue
            start_text,end_text=lines[1].split(" --> ",1)
            def seconds(value):
                hh,mm,rest=value.split(":")
                ss,ms=rest.split(",")
                return int(hh)*3600+int(mm)*60+int(ss)+int(ms)/1000
            start=cursor+seconds(start_text)
            end=cursor+seconds(end_text)
            output.append(
                f"{counter}\n{_timestamp(start)} --> {_timestamp(end)}\n"
                + "\n".join(lines[2:])
            )
            counter+=1
        cursor += segment_length
    return "\n\n".join(output)+"\n"

