# Day 2 — visual quality and scene direction

## Scope

Day 2 improves the existing visual system without replacing the editorial provider chain, licensed-media sourcing, FFmpeg renderer, voiceover pipeline, or human approval workflow.

## Implemented

- Four deliberate caption-panel layouts with bounded text sizing and overflow rejection.
- Scene-specific still-image camera movement, including restrained push, pull, pan and tilt directions.
- Scene-aware image-generation prompts with focal hierarchy, natural lighting, vertical framing and overlay-safe space.
- Concise stock-search queries derived from the scene subject and action.
- Four-beat visual continuity guidance: opening, development, re-hook and payoff.
- Restrained animated Nūr emerald accent, with bounded timing and alternating direction.
- Narration/context terms and selected-asset exclusions to reduce repeated stock footage and photographs.
- Vertical 1080×1920 scene composition and editorial poster output.

## Automated verification

The deterministic unit tests cover prompt composition, scene ordering, camera expressions, caption overflow, poster/scene dimensions, accent filter construction and asset exclusion behavior. The dedicated Day 2 workflow runs the repository test suite on pull requests targeting the stabilisation branch and supports manual dispatch.

Passing automated tests verifies implementation mechanics. It does not prove that a generated video is aesthetically coherent, factually accurate, correctly licensed, or ready to publish.

## Required human review before Day 2 sign-off

Generate a fresh complete package and inspect the poster and 9:16 video on a phone. Review:

1. Whether each scene visibly matches its narration and story beat.
2. Whether the four scenes form a coherent sequence without repetitive stock imagery.
3. Whether captions, labels and overlays remain legible and unclipped.
4. Whether Nūr emerald accents are consistent without tinting source photography unnaturally.
5. Whether transitions, voice pacing, pronunciation and loudness sound natural.
6. Whether every external asset has usable source and licence attribution.
7. Whether the payoff offers a practical, compassionate next step.

Record the reviewer, run identifier, output artifact and any defects before marking human review complete.

## Safeguards

- No new API, credential, dependency or paid generation service is required for the Day 2 visual system.
- Original local artwork must be labelled as illustration, not photography.
- Provider enablement, licensing checks, free-only safeguards and human approval remain in force.
- No automatic public social publishing is introduced.

## Status

**Technical implementation:** present in the stabilisation branch after the Day 2–10 consolidation.

**Automated verification:** the merged consolidation had successful CI runs. Any subsequent changes require fresh CI.

**Human visual/audio sign-off:** outstanding until a new production artifact is generated and reviewed.
