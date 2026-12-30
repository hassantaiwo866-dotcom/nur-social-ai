# Production activation marathon — 30 December 2026

Branch: `marathon/production-activation` (from `origin/development e650443`).
Status: private review packages only; no publishing, no paid providers, no secrets in artifacts.

## Real provider evidence (strict AI media mode)

All runs below dispatched `nur_schedule.yml` with the exact failing Day 1 storyboard
(`"New year, same 1am"`), `studio_author_provider: gemini`,
`NUR_STRICT_AI_MEDIA=true`, `NUR_FREE_ONLY=true`, `CLOUDFLARE_MAX_IMAGES_PER_RUN=5`,
`NUR_APPROVED=""`. No publishing was authorized or performed.

| Run | Outcome | What actually happened |
| --- | --- | --- |
| `52756533328` (`nur-marathon-day1-proof-01`) | failed | Workflow did not pass `NUR_STUDIO_AUTHOR_PROVIDER` to storyboard validation; plan validation rejected the storyboard before critique. Fixed in `b988c7f`. |
| `52757001325` (`nur-marathon-day1-proof-02`) | failed after media generation | Real Groq `openai/gpt-oss-120b` independent critique approved 26/30 (all six criteria ≥4). Real Cloudflare Workers AI FLUX.2 Klein reference + 4 conditioned scenes succeeded under the 5-image cap; poster reused scene 1. Real edge-tts voiceovers and FFmpeg join produced `nur_reel.mp4` at **32.70s**, failing the 20–30s rulebook gate. No local/stock fallback occurred. Fixed with `duration_policy.py`. |
| `52758423191` (`nur-marathon-day1-proof-03`) | see final run status below | Re-run after bounded narration tempo policy. |

The `nur-day1-proof-02` private artifact (`nur-studio-production-nur-marathon-day1-proof-02`)
contained `nur_reel.mp4`, `nur_post.png`, `production_run.json` and
`studio_storyboard.json`. Its existence proves pipeline execution, **not** visual
quality, phone legibility, pronunciation or publication readiness. Human phone
review remains required.

## Code added in this marathon batch
- `story_mode.py` + regressions: removed character-identity false positives from
  negative-constraint and production-direction clauses while still failing closed
  on genuine second-character mentions; canonical wardrobe preserved verbatim.
- `.github/workflows/nur_schedule.yml`: passes optional `studio_author_provider`
  into storyboard validation; preserves prior `nur-visual-system` fix on this branch.
- `nur_generator.py`: preserves founder-directed rulebook provenance (including
  author provider) through plan validation so the independent second-model
  critique still runs with a different provider.
- `duration_policy.py`: measures generated speech, applies bounded `atempo`
  (≤1.25×) so exports fit 20–30s without clipping, and fails closed on
  infeasible scripts.
- `campaign_plan.py`: deterministic 30-day campaign plan template, import and
  validation (day numbers, pillar shares, post types, platforms, dates, copy gates,
  Days 1/4/6 rehearsal milestones). No jobs are scheduled.
- `platform_packaging.py`: per-platform manual handoff drafts for TikTok,
  Instagram, YouTube Shorts, Facebook, LinkedIn and Reddit, with caption limits,
  hashtag caps, safe-zone notes, AI-disclosure text and approval/QA gates.
- `review_workflow.py`: records approve / request-changes / reject decisions and
  writes a bounded human-authored regeneration request for non-approved verdicts.
  Approval still never enables publishing.
- `results_ledger.py`: append-only operator-entered results ledger and advisory
  learning summary. No analytics API is connected; no metrics are invented.

## Still required before any publication
- Confirm final strict-AI Day 1 proof run passes the 20–30s gate and QA.
- Human phone review of the actual generated image, video, captions, audio,
  pronunciation, anatomy, continuity, watermark and brand consistency.
- Explicit founder approval of the rulebook, audience assumptions, claims and
  each individual package.
- Manual platform upload, AI labelling, subreddit rules check (Reddit is always
  manual), and human-entered results recording.
