# Nūr Media Rulebook v1 — implementation status

Version: 1.0 (11 December 2026)  
Status: implementation baseline; founder approval and live-media review remain required.

## Audience and scope
The initial target assumptions are adults aged 18–35, Nigeria, English, Instagram and TikTok. These are planning assumptions, not verified audience analytics.

## Implemented in code
- Central policy module: `media_rulebook.py`.
- Weighted pillar definitions: Recognition 30%, Practical tools 30%, Starting again 20%, Purpose and growth 10%, Building Nūr 10%.
- Renderer selection is deliberately limited to the currently supported short-video format. Carousel, story, poster-only, product-demo and founder-note specifications are recorded but not falsely represented as end-to-end production support.
- Banned/shaming/guarantee/medical-claim phrase checks.
- Religious-content detection blocks automated progression pending a checked source and human approval. This is a conservative gate, not a religious ruling engine.
- Product capability claims are blocked unless the feature name appears in the verified-features allowlist. The allowlist is empty by default; no protection feature is approved for promotion by this change.
- Rulebook metadata is attached to production plans and review packages.
- Human review remains mandatory.

## Existing pipeline retained
- Four AI-generated still scenes plus a character reference; poster reuses an existing scene asset.
- Cloudflare Workers AI Free-plan opt-in, explicit free-plan confirmation and five-image ceiling remain unchanged.
- Strict AI-media mode remains fail-closed. No stock or local-art fallback is introduced.
- FFmpeg still produces motion from still imagery; this is not full AI motion video.
- Private review package only; no social publishing or scheduling.

## Not implemented by this change
- Six independently generated shots plus end card: incompatible with the current five-image generation cap. A shot/asset reuse design or a separately verified compliant provider is required before changing the cap.
- True timed word-level captions and the full 20–30 second target are not yet guaranteed by the current renderer.
- Second-model critique before image generation is not yet integrated. Deterministic policy validation is not represented as a second AI opinion.
- Visual defect detection for fused fingers, warped screens, face/wardrobe continuity, or safe-zone composition remains human review.
- AI-generated realistic people/scenes/voices require disclosure at the publishing platform. Publishing is not connected, so the current private package records the disclosure requirement rather than claiming the platform label was applied.
- A full 24/30 human score with a minimum of 3 per criterion and rejection-reason workflow remains outstanding.
- Platform-native carousel/story/product-demo/founder-note production remains future work.

## Founder decisions still needed
- Confirm audience and platform assumptions.
- Approve the rulebook text and the weighted shares.
- Approve the verified-features list only after each feature is checked against the current app and real device.
- Approve any religious material individually with a checked source.
- Approve any future change to image provider, image count, cost ceiling or publishing permissions.

## Validation
Unit tests cover policy selection, hard-rule blocking, religious and product-claim gates, and metadata. They do not establish visual quality, provider availability, licensing suitability, platform labelling or publication approval.
