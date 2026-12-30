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
| `52758423191` (`nur-marathon-day1-proof-03`) | failed at QA | Bounded `atempo` 1.1098× brought the export to 29.5s and passed the duration gate, but QA caught `"NŪR"` in the preserved founder-directed `pillar_label`; `run_qa` requires the canonical `Nūr` wordmark. Fixed in `24c837e`. |
| `52759316058` (`nur-marathon-day1-proof-04`) | **completed success** | Real Groq `openai/gpt-oss-120b` independent critique approved 30/30 (author provider `gemini`). Real Cloudflare Workers AI FLUX.2 Klein reference + 4 conditioned scenes under the 5-image cap (`reference_conditioned`, `original_only`, no stock). Real edge-tts narration adjusted with bounded 1.1098× `atempo` without clipping. Real FFmpeg export: 29.5s, 1080×1920, 24 fps, h264/AAC, 1080×1350 poster; QA passed all ten checks and four scene technical checks. Private artifact `nur-studio-production-nur-marathon-day1-proof-04` (ID `18244064807`, 5 files) uploaded. |

Technical-only inspection of the proof-04 MP4 found no black frames
(`blackdetect=d=0.2:pix_th=0.10`) and audio mean `-17.7 dB`, peak `-1.4 dB`
(`volumedetect`; no clipping). These checks do **not** certify visual quality,
anatomy, continuity, watermark absence, caption sync, pronunciation or phone
legibility. Human phone review of the private artifact remains required before
any publication decision.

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
- `rehearsal.py` + `docs/DAY1_REHEARSAL_AND_SCHEDULING.md`: deterministic offline
  Day 1/4/6 rehearsals over a real private package, plus scheduling/retry policy.

Offline rehearsals were exercised against the real `latest_post.json` and
`production_run.json` from proof-04: Days 1, 4 and 6 passed; six platform manual
handoff drafts plus `handoff.md` were generated; a `needs_revision` review
produced a bounded regeneration request; the results ledger returned
`insufficient_data` with one `not_published` row.

## Still required before any publication
- Human phone review of the actual generated image, video, captions, audio,
  pronunciation, anatomy, continuity, watermark and brand consistency.
- Explicit founder approval of the rulebook, audience assumptions, claims and
  each individual package.
- Manual platform upload, AI labelling, subreddit rules check (Reddit is always
  manual), and human-entered results recording.
