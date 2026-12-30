# Day 3 — storytelling and visual direction

## Goal
Short videos become coherent micro-stories rather than four disconnected scenes. Default progression: Hook/Open Loop → Development → Re-hook → Payoff.

## Story rules
- Scene 1 begins with curiosity, relatable tension or a useful counterpoint. No logo intro.
- Scene 2 develops the idea with concrete context.
- Scene 3 changes perspective or adds a detail to renew interest.
- Scene 4 resolves the central question and offers a compassionate, practical action.
- No shame, guilt, fear, fabricated statistics or manipulative cliffhangers.
- A natural loop is optional; clarity and truthful payoff come first.

## Visual styles
- cinematic_documentary: calm premium real-world footage/photography (default).
- tactile_editorial_collage: selective torn-paper, marker, paper texture and editorial cutout elements.
- hybrid_documentary_collage: documentary base with restrained tactile overlays.
Do not force collage into every scene. Preserve Nūr forest green, warm ivory and muted gold. Avoid clutter. Selective stop-motion-like overlay motion is an option, not a blanket frame-rate change.

## Scene metadata
Each scene includes voiceover, on-screen text, image prompt, camera direction, movement, asset type, transition and sound-effect direction. Defaults keep older provider responses compatible.

## Visual treatment integration
The renderer now supports a restrained tactile caption treatment for the collage and hybrid styles: warm-ivory paper panels with imperfect cut edges and a marker-like gold accent. Documentary style retains the original clean caption system. The paper treatment is rendered for both still scenes and transparent video overlays. This is a first implementation of the style—not a full scrapbook animation system; Polaroid frames, torn-paper scene transitions, animated marker strokes, paper texture and dedicated tactile sound libraries remain future work.

## Verification
Prompt and local validation enforce story structure and scene direction. Unit tests validate accepted/rejected plans. This does not verify actual visual quality, pacing, sound design, provider availability or collage rendering; generated media still needs human review.


## Character and audio consistency hardening

- Original-character prompts are checked for contradictory gendered subjects and named second protagonists before media generation. Conflicting prompts fail validation rather than being silently merged with the canonical lead description.
- The identity check ignores explicit exclusion instructions (`Negative constraints: no other people, no woman`, `Do not show her face`, `Avoid another character`) and production-direction vocabulary (`near Natural window light`, `Lighting is soft`) so compliant AI Director storyboards do not produce false character-identity failures. Genuine positive second-character mentions still fail closed.
- The generation brief explicitly requires one unnamed recurring adult male lead across all four scenes.
- Every scene carries separate foreground sound-effect and ambient-sound directions. Missing or explicit `none` audio directions fail structural validation.
- The independent editorial critic receives character identity, character direction, camera/movement, foreground sound and ambient sound fields, and is instructed to inspect continuity and audio completeness.
- These checks reduce avoidable prompt contradictions but do not prove image-level identity continuity or final audio quality. Visual/audio human review remains mandatory.

## Caption and scene-join timeline correction

- The production renderer uses one combined proportional-timing SRT for the four story narrations and closing-card narration; it no longer writes unused per-scene SRT files.
- The video renderer uses four transitions for the five rendered segments. The shared transition duration is 0.35 seconds.
- The four story segments have 0.6 seconds of trailing padding; the visual join consumes 0.35 seconds of that padding. Audio narration remains sequential and is not cut. The end card retains its full segment duration.
- Caption offsets follow the same effective audio segment durations. Timing remains proportional to word count, not speech-recognition alignment, and must be checked against the rendered audio.


## Wardrobe and on-screen copy consistency

- The recurring lead's canonical outfit is defined once in `story_mode.py`. Provider-authored wardrobe clauses are normalised so they cannot introduce a second colour or garment variant alongside the canonical outfit, including when the canonical character bible is embedded in the same prompt.
- Each scene's on-screen text is derived as a concise verbatim excerpt from that scene's voiceover before independent critique. This removes paraphrase drift between spoken and displayed copy.
- The production plan normalizer derives each scene's on-screen text as a concise verbatim excerpt from its voiceover before story-format validation and independent critique. Unit tests cover the transformation and preserve existing story-format validation behavior.
- These deterministic text checks do not prove that generated images visually preserve the outfit; human review of the four images remains required.
