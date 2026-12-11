"""Approximate timed captions for Nūr scene narration.

Word timing is proportional to spoken word count, not speech recognition.
Every cue contains 3–7 words where possible and must be checked against audio.
"""
from __future__ import annotations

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
