"""Original character-story policy for Nūr short-form films.

This module is deterministic and provider-independent. Textual identity guidance
is not a substitute for visual-reference conditioning; the manifest makes that
limitation explicit until a provider reference is supplied.
"""
from __future__ import annotations

CHARACTER_ID = "nur_lead_01"
CHARACTER_DESCRIPTION = (
    "The recurring fictional lead is an adult man in his late twenties with "
    "medium-brown skin, short natural coiled hair and a neatly trimmed beard. "
    "He wears the same deep forest-green overshirt over a warm ivory crew-neck "
    "shirt and charcoal trousers, with no visible logos or changing accessories. "
    "Keep his face, hairstyle, skin tone, apparent age, body proportions and "
    "clothing recognisably identical in every scene."
)

STORY_SOURCE_POLICY = "original_only"


def apply_original_story_policy(video: dict) -> dict:
    """Apply the no-stock story contract and stable fictional character identity."""
    if not isinstance(video, dict):
        raise ValueError("video must be an object")
    video["story_mode"] = "original_character_story"
    video["visual_source_policy"] = STORY_SOURCE_POLICY
    character = video.get("character")
    if not isinstance(character, dict):
        character = {}
    character["character_id"] = CHARACTER_ID
    character["description"] = CHARACTER_DESCRIPTION
    character["reference_status"] = "provider_reference_pending"
    video["character"] = character

    scenes = video.get("scenes")
    if not isinstance(scenes, list):
        raise ValueError("video scenes must be a list")
    scene_directions = (
        ("over_shoulder", "soft_depth", "Intimate close over-the-shoulder framing; the lead and phone remain readable."),
        ("full_frame", "environmental_depth", "Medium framing in the same established room; show the next believable consequence."),
        ("cinematic_detail", "soft_depth", "Close detail of the lead choosing to put the phone down; preserve the same sleeves and hands."),
        ("wide_environment", "natural_cinematic", "Wider hopeful composition with the same lead taking a grounded next step."),
    )
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise ValueError("each scene must be an object")
        scene["visual_asset_type"] = "original_character_scene"
        scene["character_id"] = CHARACTER_ID
        composition, depth_treatment, camera_direction = scene_directions[index] if index < len(scene_directions) else ("full_frame", "natural_cinematic", "Keep the same visual world.")
        scene.setdefault("composition", composition)
        scene.setdefault("depth_treatment", depth_treatment)
        scene.setdefault("camera_direction", camera_direction)
        scene.setdefault("character_direction", CHARACTER_DESCRIPTION)
        prompt = str(scene.get("image_prompt", "")).strip()
        if prompt and CHARACTER_DESCRIPTION not in prompt:
            scene["image_prompt"] = (
                f"{CHARACTER_DESCRIPTION} Scene action: {prompt} "
                "Preserve the exact same character identity and clothing."
            )
    return video
