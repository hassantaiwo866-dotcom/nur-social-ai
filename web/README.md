# Nūr Studio

## Run locally

```bash
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

## Existing AI providers

- Text: Google Gemini is primary; Groq is the configured backup. Set `GEMINI_API_KEY` and/or `GROQ_API_KEY`. Optional model preferences are checked against each account's live model catalogue.
- Images: Cloudflare Workers AI FLUX.2 Klein 4B. This is disabled by default and requires `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` and `ENABLE_CLOUDFLARE_IMAGE_GENERATION=true`. Confirm the account is on Workers Free and check its remaining daily allowance before enabling. Do not enable this on Workers Paid.
- There is no OpenAI dependency, no paid image fallback and no local image substitution in the Studio image endpoint. If the selected provider is unavailable, generation fails with an explicit error.

GitHub Actions secrets are not automatically copied to a local computer. Add provider credentials to your local `.env.local` only if you want to run the corresponding provider locally. Never commit real credentials or paste them into chat.

Production deployments must also set `NUR_APP_ACCESS_USER` and a random `NUR_APP_ACCESS_PASSWORD` of at least 20 characters. The app fails closed when production authentication is not configured.

See [the repository web studio guide](../docs/WEB_STUDIO.md) for architecture, validation and current limitations.

## Private production from the Studio

The Studio dispatches the existing `nur_schedule.yml` workflow (already present on the default branch) against `development`, submitting either a reviewed four-scene storyboard or a campaign brief. When a brief is submitted, Gemini/Groq generate the editorial plan on the Actions runner. The workflow uses the repository's existing Gemini, Groq and Cloudflare Actions secrets, then uploads a private review package. It never publishes to social platforms.

For this bridge, create a fine-grained personal access token scoped only to `hassantaiwo866-dotcom/nur-social-ai` with **Actions: Read and write** repository permission. Add it as `NUR_GITHUB_TOKEN` in your local `.env.local`. This token is not an AI provider key; it only dispatches the workflow and reads its status/artifact. Do not paste it into chat or commit it.

The local Studio's instant Creative Director, copy and image endpoints still call their configured provider adapters and require provider credentials in the local server environment. The new **Generate & produce with connected AI** action avoids that duplication by sending the brief to GitHub Actions, where the existing repository secrets are used. The Studio production workflow currently uses AI-generated scene stills and FFmpeg motion. Agnes AI video motion is disabled until its current pricing and access are separately verified.
