# Nūr Media Rulebook v1 — implementation status

Version: 1.0 (11 December 2026)  
Status: implementation baseline; founder approval and live-media review remain required.

## Audience and scope
The first-audience assumptions are adults aged 18–35, Nigeria, English, Instagram and TikTok. These are test assumptions, not measured audience facts.

## Implemented
- `media_rulebook.py` centralises pillar definitions, starting shares, supported format specifications and deterministic content gates.
- Pillar shares: Recognition 30%, Practical tools 30%, Starting again 20%, Purpose and growth 10%, Building Nūr 10%.
- The renderer currently supports short video only. Carousel, poster, story, product-demo and founder-note formats are specifications, not complete renderers.
- Selected shame/stigma, fake urgency, guarantee/medical claims, religious-content markers, high-risk explicit visual prompts and unverified Nūr product claims are blocked before image generation. Shame checks target degrading statements about a person's worth; neutral/supportive discussion of setbacks, failure and vulnerability is permitted. These deterministic phrase checks are safeguards, not semantic understanding. Rejections identify the field path and rule category without echoing the submitted copy.
- The verified-feature allowlist is empty by default. Protection and other capability claims remain unapproved until real-device verification and founder approval.
- Provider-generated editorial plans and Studio storyboards pass a second-model critique using a configured provider different from the author. The author provider is recorded. A valid critic rejection or score below 24/30 (or any criterion below 3) stops production; another model cannot overrule a valid rejection. If the only eligible independent provider is unavailable after bounded retries, strict production stops and reports that provider's sanitized failure; the author is never reused as its own critic.
- A separate deterministic editorial quality gate also runs before image generation.
- Timed SRT captions are generated in 3–7-word cues, proportionally timed to narration, combined across scenes/end card and burned into the MP4. They are not speech-recognition word timings and require audio review.
- Human review has six 1–5 criteria, 24/30 minimum, no criterion below 3, hard-rule confirmation, AI-disclosure confirmation, four role-specific check groups and rejection/revision reasons.
- `review_submission.py` validates a supplied JSON review and records the verdict in the private package. This is a command-line process, not an in-Studio review interface.
- Technical visual checks cover file integrity, portrait dimensions/resolution, 20–30 second duration and extreme exposure. They do not reliably detect fused fingers, warped screens, face/wardrobe drift, unsafe context or story-to-image mismatch.
- `duration_policy.py` measures generated narration and applies bounded `atempo` (0.90×–1.25×) so the joined export stays within 20–30 seconds without clipping speech. The audio transform enforces the same tempo bounds independently of the planner; scripts that cannot fit inside that bound fail closed with a rewrite request.
- `campaign_plan.py` imports and validates a 30-day calendar against rulebook pillar shares, post types, platforms, dates and copy gates. It is offline and creates no scheduled jobs.
- `platform_packaging.py` prepares manual handoff drafts for TikTok, Instagram, YouTube Shorts, Facebook, LinkedIn and Reddit, including caption limits, hashtag caps, AI-disclosure text and safe-zone notes. Caption limits include appended hashtags; Reddit remains text-first with zero hashtags and always manual, with no API posting or automation.
- `results_ledger.py` accepts whole-number, non-negative operator metrics only. A confirmed publication requires a canonical publication date and at least one platform; unpublished/failed rows cannot carry publication dates or metrics.
- Private review package only. No social publishing or scheduling is connected.

## Current production constraints
- Four AI-generated still scenes plus one character reference. The poster reuses an existing scene image.
- Cloudflare Workers AI Free-plan opt-in and five-image ceiling remain unchanged.
- Strict AI media mode fails closed; no stock or local-art substitution is introduced.
- FFmpeg adds motion to still images. This is not full AI-motion video.
- The Creative Director can target 20, 25 or 30 seconds; the measured-speech tempo policy must still keep the rendered export inside the 20–30 second gate, and an infeasible script stops production.

## Not yet implemented or not guaranteed
- Six independently generated images plus an end card. This conflicts with the current five-image limit and needs a compliant asset strategy first.
- Speech-recognition word-level caption alignment.
- Automated semantic visual inspection, anatomy validation, continuity verification and platform-safe-zone detection. Packaging emits safe-zone notes for human checking; it does not measure overlay positions.
- Commercial music sourcing and licence verification.
- Embedded Studio review interface and one-click approval submission.
- Platform-native AI label application; publishing is not connected.
- End-to-end carousel, poster, story, product-demo and founder-note renderers.
- Four-week platform analytics and automatic content adaptation.

## Founder approval still needed
- Confirm audience/platform assumptions and pillar shares.
- Approve the rulebook and visual direction.
- Approve verified-feature claims only after real-device checks.
- Approve each religious item with a checked source.
- Decide whether commercial music licensing is in scope.

## Validation limits
CI tests exercise deterministic and mocked paths. They do not prove live provider availability, actual generated-media quality, voice pronunciation, caption sync, music rights, platform labelling or publication readiness. A live private production run and human phone review remain required.
