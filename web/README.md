# Nūr Studio

## Run locally

```bash
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000. Configure `OPENAI_API_KEY` in `.env.local` before using generation. Never commit real keys.

Production deployments must also set `NUR_APP_ACCESS_USER` and a random `NUR_APP_ACCESS_PASSWORD` of at least 20 characters. The app fails closed when production authentication is not configured.

See [the repository web studio guide](../docs/WEB_STUDIO.md) for architecture, validation and current limitations.
