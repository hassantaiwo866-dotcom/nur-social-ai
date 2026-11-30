# Nūr Social AI — full repository audit and single-branch build plan

**Audit date:** 30 November 2026  
**Audited source:** `main` at `2dc50f702e99d355f6afc73456d846886b7ed181` plus the latest topic-history commit visible during the audit  
**Implementation branch:** `development`  
**Status:** Audit findings recorded; first implementation batch committed to `development`; CI fixes are being verified. This is not a production-readiness declaration.

## 1. Executive finding

The repository has a working editorial/media pipeline, provider adapters, a four-beat story structure, media rendering, run manifests, automated structural QA, human-review packaging, private Telegram review delivery, and a separate manual preview workflow.

It does **not** yet implement the requested original character-led short-film system. The approved cinematic strategy already documents that gap.

The current production loop attempts Pixabay video for every scene whenever `PIXABAY_API_KEY` exists. The current continuity module only supplies textual scene-position directions. It does not persist a character reference image or pass a visual identity reference into scene generation.

## 2. Repository and workflow findings

### Current default branch and recent activity
- Default production source: `main`.
- Recent release commit: `2dc50f702e99d355f6afc73456d846886b7ed181`.
- A subsequent topic-history update was visible as `32872e518bdf81898ca6ae1fcbf21b38e04286bc`.
- The repository contains many historical feature, day, fix, audit and stabilisation branches. They are not all separate products; many represent stacked development work and prior integration stages.
- A single new working branch, `development`, has been created from `main`. New work for this initiative will stay on that branch. Existing branches are left untouched.

### Workflows
- `.github/workflows/ci.yml`: compiles Python files and runs unittest discovery on pushes and pull requests.
- `.github/workflows/production-preview.yml`: manual, one-package preview. It deliberately blanks provider credentials and disables image/video providers. It checks out `main` only at present, so it cannot yet preview the new development branch.
- `.github/workflows/nur_schedule.yml`: scheduled Mon/Wed/Fri three-day production. It supplies configured provider secrets, attempts private Telegram review delivery and commits topic history. It is not a public social publisher.
- Preview success proves the no-credential fallback path and its structural checks ran. It does not validate production provider output, character continuity or artistic quality.

## 3. Existing implemented foundations

| Area | Existing implementation | Limitation |
|---|---|---|
| Editorial planning | Gemini/Groq with local fallback in `nur_generator.py` | AI plan quality is advisory-scored; fallback is template-based |
| Story structure | Four beats: Hook/Open Loop, Development, Re-hook, Payoff | Narrative structure does not itself ensure visual continuity |
| Audience connection | `storytelling.py` prompt rules | No visual proof that scenes form one story |
| Visual continuity | `visual_continuity.py` | Textual direction only; no persistent visual reference |
| Prompt composition | `visual_prompting.py` | No reference-image identity contract |
| Image providers | Cloudflare FLUX.2 Klein, Gemini opt-in, Pixabay, Wikimedia and local illustration | Provider capability and fallback behaviour differ |
| Reference image capability | Cloudflare Klein adapter accepts up to four reference images smaller than 512×512 | Main generator currently calls it without reference images |
| Stock video | Pixabay adapter downloads and validates clips | Generator attempts stock video first for every scene when configured |
| Video animation | Agnes image-to-video bridge | Disabled by default and dependent on manual free-price confirmation; do not enable without verifying current price |
| Rendering | Pillow/FFmpeg scene overlays, transitions, audio processing, poster rendering | Current scene treatment is still image/stock clip led; no complete character-film renderer |
| QA | Structural editorial score, media metadata validation, non-shaming phrase checks | No reliable automated aesthetic, story-match or character-identity score |
| Reliability | Sanitised run manifest, bounded diagnostics and failure recording | Sanitisation is pattern-based, not a guarantee that every possible secret format is caught |
| Review | Human-review checklist and optional private Telegram delivery | Human visual review remains necessary |

## 4. Confirmed gaps and risks

1. **Stock-first behaviour:** scene generation attempts Pixabay video first when the key exists. This is contrary to the new original-story requirement.
2. **No persistent character identity:** the pipeline has no canonical character asset, approved reference sheet or character ID passed to image generation.
3. **Text-only continuity:** prompt instructions can encourage consistency but cannot guarantee the same face, clothes or proportions.
4. **Fallback mismatch:** preview has no provider credentials, so its local artwork is not representative of a provider-generated character film.
5. **Poster and story are coupled:** the pipeline currently generates a separate editorial photo for the poster before rendering the four video scenes. This consumes provider capacity that could otherwise support character references and scenes.
6. **Provider limits matter:** Cloudflare Klein supports up to four small reference images, but the current shared per-process image cap is five. A character sheet plus four scenes already consumes five calls, so the poster strategy and generation budget must be redesigned deliberately.
7. **Agnes is not a dependable default:** its adapter is opt-in, limited and price-sensitive. No production design should assume free video generation.
8. **QA is incomplete for creative quality:** media validation confirms dimensions, duration, frame rate and audio presence, not whether the film is compelling, coherent or visually excellent.
9. **Documentation drift:** README and provider docs still describe stock video as preferred. These must be updated as the actual behaviour changes.
10. **Test coverage issue:** the cinematic strategy document notes a collage-style test in `tests/test_media_quality.py` is located after the unittest main guard and is not discovered by normal unittest discovery. Correct this when touching that test module.

## 5. Target product direction

Nūr Social AI should produce original, story-led short films rather than stock-footage slideshows.

### Required creative contract
- A recurring fictional lead character with a stable character ID and approved visual reference sheet.
- Character appearance, clothing, age presentation, proportions and visual style remain consistent between scenes and episodes where the character is reused.
- Each film has a complete narrative: recognition/opening, tension/development, reframe/turning point, practical payoff.
- Scene images and environments are created for the specific story. No stock visual may silently replace a story scene.
- If reference-capable generation is unavailable, use a coherent original designed treatment or fail the scene with a clear reason. Never quietly substitute unrelated stock media.
- Stock media may be used only in a separately designated editorial/documentary format, not in original character-story mode.
- AI-generated imagery must be identified accurately in the asset manifest; no generated scene may be represented as documentary footage.
- Human review, asset-rights checks, no-shame language, privacy and no automatic public publishing remain mandatory.

### Target production sequence
1. Generate the story and its emotional/practical arc.
2. Resolve the recurring character ID and character brief.
3. Generate or load the approved character reference sheet.
4. Create a scene-by-scene storyboard with actions, framing, setting and continuity notes.
5. Generate every scene using the approved character reference where the provider supports it.
6. Animate scene stills only through an explicitly enabled, cost-verified provider; otherwise use deliberate local camera motion.
7. Assemble voice, sound, transitions and captions.
8. Run structural, provenance, source-policy and continuity checks.
9. Require human review of the complete film and poster.

## 6. Single-branch working agreement

- All implementation for this initiative goes to `development`.
- Do not create separate branches for day numbers, individual features or individual fixes.
- Keep commits focused and clearly named, but commit them to the same branch.
- Run CI on the branch and use the manual preview against that branch after the preview workflow is updated.
- Merge to `main` only after tests pass and a fresh rendered pilot receives human review.
- Do not delete historical branches as part of this change.

## 7. Build phases

### Phase 1 — story-mode policy and schema
- Add explicit `original_character_story` mode.
- Add stable character metadata and per-scene source policy.
- Make stock use opt-in by explicit scene policy; no stock fallback in character-story mode.
- Keep legacy editorial mode available and backward-compatible.

### Phase 2 — character reference continuity
- Create canonical character brief and reference asset workflow.
- Use Cloudflare Klein's existing reference-image input where enabled and verified.
- Enforce its four-reference-image and under-512×512 limits.
- Record reference asset hash/ID in the run manifest.
- If a provider cannot use the reference, report the limitation rather than claiming continuity.

### Phase 3 — original scene and preview rendering
- Replace generic local geometric fallback for story mode with a coherent original illustrated character sequence.
- Rework poster generation so it can reuse approved story artwork rather than consume an unnecessary separate provider generation.
- Ensure preview and production follow the same story plan and source policy; only provider capability should differ.

### Phase 4 — animation and cinematic assembly
- Improve shot variation, movement, sound design, pacing and transition choices.
- Keep Agnes disabled unless current pricing and account access are independently verified.
- Avoid adding new paid providers or credentials without approval.

### Phase 5 — creative QA and release
- Add tests for source policy, character metadata, reference handling, fallback rules and manifest provenance.
- Correct the undiscovered test placement.
- Run full CI, generate a fresh pilot from `development`, inspect every scene and the complete film, then decide whether it is ready to merge.

## 8. Acceptance criteria

A story-mode pilot is not complete until:
- The same fictional character is recognisable throughout the film.
- Scene actions form one continuous, understandable story.
- Story scenes contain no stock footage or stock-photo fallback.
- Preview uses an honest original designed fallback when no reference-capable generator is configured.
- Production records generated-media provenance and character-reference metadata.
- The poster belongs to the same story world.
- Captions are readable and do not obscure faces or actions.
- Audio, transitions, duration, resolution and stream checks pass.
- No unapproved paid provider is called.
- Human review approves the rendered result.

**Release rule:** unit tests and a successful Actions run are necessary, but not sufficient. The rendered pilot must pass human review before the new story mode is treated as production-ready.


## 9. Implementation progress on `development`

- Added `story_mode.py` to force an original-only four-scene character story and stable lead metadata.
- Added `character_story_art.py` for deterministic local illustrations of the same fictional lead across story-specific settings and poses.
- Added a guarded FLUX.2 Klein reference workflow: one character reference, resized to 384×384, then supplied to each of four scene-generation calls. This is bounded by the existing five-image process cap.
- The poster is rendered locally and does not consume a sixth provider request.
- Story scenes disable Pixabay and Wikimedia fallback. Gemini image generation is not used for story mode because the current adapter does not accept the character reference.
- Run manifest and asset metadata record character ID, reference status, reference fingerprint and whether each scene was reference-conditioned.
- Output QA now rejects stock media in original-character story mode.
- Restored discovery of the previously misplaced collage-renderer test.
- Legacy editorial calls and legacy QA fixtures remain supported; story-only checks run only when the plan declares original-character story mode.

### Integration decisions
- PR #18 (`feature/cinematic-direction-foundation`) is 21 commits ahead and 98 behind current `main`; it diverged from the released production pipeline. It is not safe to merge wholesale. Relevant per-scene direction ideas are being ported selectively into `development` with stock-free story defaults.
- The old stabilisation and Day 9 branches are behind `main` and contain no unique commits relative to the release baseline; no merge is required.
- The old Klein integration branch is divergent, but the Klein adapter and tests are already present in `main`; its older branch is not merged.
- Historical branches are retained as records. All new work stays on `development`.
