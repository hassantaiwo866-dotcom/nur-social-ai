"""Convert a reviewed Nūr Studio storyboard into the Python renderer contract."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from story_mode import CHARACTER_DESCRIPTION
from media_rulebook import validate_content, RULEBOOK_VERSION


BEATS = ("HOOK / OPEN LOOP", "DEVELOPMENT", "RE-HOOK", "PAYOFF")


def _text(value: Any, field: str, limit: int, minimum: int = 1) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    cleaned = " ".join(value.split())
    if len(cleaned) < minimum or len(cleaned) > limit:
        raise ValueError(f"{field} must contain {minimum}–{limit} characters.")
    return cleaned


def build_python_plan(blueprint: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(blueprint, dict):
        raise ValueError("Storyboard must be a JSON object.")
    title = _text(blueprint.get("title"), "title", 100, 3)
    concept = _text(blueprint.get("creative_concept"), "creative_concept", 600, 20)
    visual_language = _text(blueprint.get("visual_language"), "visual_language", 700, 20)
    scenes = blueprint.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != 4:
        raise ValueError("Studio production requires exactly four scenes.")

    character_bible = _text(
        blueprint.get("character_bible", CHARACTER_DESCRIPTION),
        "character_bible", 800, 20,
    )
    if character_bible != CHARACTER_DESCRIPTION:
        # The Python renderer has one documented recurring character. Reject
        # conflicting identity bibles instead of silently changing continuity.
        if CHARACTER_DESCRIPTION.lower() not in character_bible.lower():
            raise ValueError("The storyboard character bible must preserve Nūr's configured recurring lead.")

    converted = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise ValueError(f"Scene {index + 1} must be an object.")
        narration = _text(scene.get("narration"), f"scene {index + 1} narration", 500, 8)
        on_screen = _text(scene.get("on_screen_text"), f"scene {index + 1} on_screen_text", 100, 2)
        description = _text(scene.get("visual_description"), f"scene {index + 1} visual_description", 1200, 20)
        image_prompt = _text(scene.get("image_prompt"), f"scene {index + 1} image_prompt", 1800, 30)
        camera = _text(scene.get("camera_direction"), f"scene {index + 1} camera_direction", 500, 8)
        movement = _text(scene.get("movement"), f"scene {index + 1} movement", 500, 8)
        lighting = _text(scene.get("lighting"), f"scene {index + 1} lighting", 400, 8)
        sound = _text(scene.get("sound_design"), f"scene {index + 1} sound_design", 400, 4)
        transition = _text(scene.get("transition"), f"scene {index + 1} transition", 160, 3)
        continuity = _text(scene.get("continuity_notes"), f"scene {index + 1} continuity_notes", 500, 8)
        # Carry all director instructions into the image model prompt. The
        # recurring identity is also injected by story_mode.py at validation.
        production_prompt = (
            f"Visual language: {visual_language}. "
            f"Character bible: {character_bible}. "
            f"Scene: {description}. Image direction: {image_prompt}. "
            f"Camera: {camera}. Movement: {movement}. Lighting: {lighting}. "
            f"Continuity: {continuity}."
        )
        converted.append({
            "beat": BEATS[index],
            "voiceover": narration,
            "on_screen_text": on_screen,
            "image_prompt": production_prompt[:2048],
            "camera_direction": camera,
            "movement": movement,
            "visual_asset_type": "original_character_scene",
            "transition": "fade",
            "sound_effect": sound,
            "lighting_direction": lighting,
            "continuity_notes": continuity,
        })

    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:64] or "studio-campaign"
    captions = " ".join(scene["voiceover"] for scene in converted)
    result = {
        "topic_slug": slug,
        "pillar_label": "AI-DIRECTED NŪR CAMPAIGN",
        "graphic": {
            "theme": "dark_forest",
            "headline": title,
            "subtext": concept[:240],
            "photo_prompt": converted[0]["image_prompt"],
        },
        "caption_image": f"{concept}\n\nBuild the person you want to become.\n\n#Nūr #SelfControl #PersonalGrowth",
        "caption_video": f"{captions}\n\nBuild the person you want to become.\n\n#Nūr #SelfControl #PersonalGrowth",
        "video": {
            "title": title,
            "visual_style": "cinematic_documentary",
            "scenes": converted,
        },
    }
    validate_content(result)
    result["rulebook"] = {
        "version": RULEBOOK_VERSION,\n        "author_provider": os.environ.get("NUR_STUDIO_AUTHOR_PROVIDER", "").strip().lower(),
        "pillar": "founder_directed",
        "pillar_label": "Founder-directed",
        "post_type": "short_video",
        "audience_assumption": "adults_18_35",
        "language_assumption": "en",
        "platform_assumptions": ["instagram", "tiktok"],
        "human_review_required": True,
        "ai_media_disclosure_required_if_realistic": True,
    }
    return result


def main() -> None:
    raw = os.environ.get("NUR_STUDIO_BLUEPRINT_JSON", "")
    if not raw:
        raise SystemExit("NUR_STUDIO_BLUEPRINT_JSON is required.")
    if len(raw.encode("utf-8")) > 48_000:
        raise SystemExit("Studio storyboard exceeds the 48 KB input limit.")
    try:
        blueprint = json.loads(raw)
        plan = build_python_plan(blueprint)
    except Exception as error:
        raise SystemExit(f"Studio storyboard rejected: {type(error).__name__}: {error}") from None
    destination = Path(os.environ.get("NUR_STUDIO_PLAN_OUTPUT", "output/studio_plan.json"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Studio storyboard validated and converted for the Nūr production renderer.")


if __name__ == "__main__":
    main()
