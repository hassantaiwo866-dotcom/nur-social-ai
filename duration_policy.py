"""Bounded timeline-duration planning for Nūr short-form exports.

The rulebook requires 20–30 second final videos. Voiceover length varies by
provider and script, so this module measures generated speech and applies a
conservative, bounded atempo adjustment before rendering. It never clips or
truncates speech, never schedules publication, and fails closed when the
required adjustment exceeds the natural-voice bound.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

SEGMENT_PADDING = 0.6
END_CARD_PADDING = 1.2
TRANSITION_DURATION = 0.35
MIN_DURATION = 20.0
MAX_DURATION = 30.0
SAFETY_MARGIN = 0.4
MAX_SPEEDUP = 1.25


def total_timeline_duration(
    scene_spoken: list[float],
    end_spoken: float,
    *,
    segment_padding: float = SEGMENT_PADDING,
    end_padding: float = END_CARD_PADDING,
    transition: float = TRANSITION_DURATION,
) -> float:
    """Return the joined video duration when all spoken tracks are sequential."""
    if not scene_spoken or any(not math.isfinite(v) or v <= 0 for v in scene_spoken):
        raise ValueError("Every scene needs a finite positive spoken duration.")
    if not math.isfinite(end_spoken) or end_spoken <= 0:
        raise ValueError("The end card needs a finite positive spoken duration.")
    if segment_padding < transition:
        raise ValueError("Segment padding must cover the video transition.")
    joins = len(scene_spoken)  # every scene plus the one end-card join
    return (
        sum(scene_spoken)
        + len(scene_spoken) * segment_padding
        + end_spoken
        + end_padding
        - joins * transition
    )


def plan_voice_tempo(
    scene_spoken: list[float],
    end_spoken: float,
    *,
    segment_padding: float = SEGMENT_PADDING,
    end_padding: float = END_CARD_PADDING,
    transition: float = TRANSITION_DURATION,
    min_duration: float = MIN_DURATION,
    max_duration: float = MAX_DURATION,
) -> dict:
    """Choose a bounded atempo factor so the final export lands in 20–30s."""
    projected = total_timeline_duration(
        scene_spoken, end_spoken,
        segment_padding=segment_padding, end_padding=end_padding, transition=transition,
    )
    fixed = (
        len(scene_spoken) * segment_padding + end_padding - len(scene_spoken) * transition
    )
    spoken = sum(scene_spoken) + end_spoken
    if spoken <= 0 or not math.isfinite(projected):
        raise ValueError("Projected timeline duration is invalid.")

    target_max = max_duration - SAFETY_MARGIN
    target_min = min_duration + SAFETY_MARGIN
    tempo = 1.0
    if projected > max_duration:
        tempo = spoken / max(0.1, target_max - fixed)
    elif projected < min_duration:
        # Slowing speech below 0.9x is unnatural; pad the closing card instead.
        tempo = max(0.9, spoken / max(0.1, target_min - fixed))
    tempo = round(tempo, 4)
    if tempo > MAX_SPEEDUP:
        return {
            "feasible": False,
            "tempo": None,
            "projected_duration": round(projected, 3),
            "required_tempo": round(tempo, 4),
            "max_tempo": MAX_SPEEDUP,
            "reason": (
                "The measured narration is too long for the 20–30 second rulebook "
                "range even at the maximum natural speed-up. Shorten the script and "
                "regenerate; speech will not be clipped."
            ),
        }
    adjusted = total_timeline_duration(
        [value / tempo for value in scene_spoken], end_spoken / tempo,
        segment_padding=segment_padding, end_padding=end_padding, transition=transition,
    )
    if adjusted < min_duration:
        return {
            "feasible": False,
            "tempo": None,
            "projected_duration": round(projected, 3),
            "required_tempo": round(tempo, 4),
            "max_tempo": MAX_SPEEDUP,
            "reason": (
                "The measured narration is too short for the 20–30 second rulebook "
                "range. Expand the script and regenerate; speech will not be padded "
                "with invented material."
            ),
        }
    return {
        "feasible": True,
        "tempo": tempo,
        "adjusted": tempo != 1.0,
        "projected_duration": round(projected, 3),
        "planned_duration": round(adjusted, 3),
        "max_tempo": MAX_SPEEDUP,
    }


def apply_voice_tempo(source: str | Path, destination: str | Path, tempo: float) -> Path:
    """Write a tempo-adjusted copy of spoken audio without truncating speech."""
    tempo = float(tempo)
    if not math.isfinite(tempo) or not 0.9 <= tempo <= MAX_SPEEDUP:
        raise ValueError(f"Voice tempo must be between 0.9 and {MAX_SPEEDUP:.2f}.")
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["ffmpeg", "-y", "-i", str(source), "-af", f"atempo={tempo:.4f}",
         "-c:a", "libmp3lame", "-b:a", "192k", str(output)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"Voice tempo adjustment failed: {result.stderr[-500:]}")
    return output
