# SM GHIBLI AI BOT

Telegram photo-editing bot with five styles:
- Ghibli-inspired hand-painted fantasy animation aesthetic (original artwork, not an official Studio Ghibli product)
- 3D Anime
- Watercolor
- Fantasy
- Chibi

The bot prefers Cloudflare Workers AI FLUX.2 Klein 4B for fast reference-image editing, then falls back to AI Horde if the Cloudflare worker is unavailable. Both providers receive the user's uploaded image as a visual reference. Prompts prioritize the same person's recognizable face, facial structure, skin tone, hair, clothing, pose, and framing. Image models can still alter details; a perfect identity match is not guaranteed.

## Image generation provider

- Primary provider: Cloudflare Workers AI `@cf/black-forest-labs/flux-2-klein-4b`, a distilled four-step image model supporting up to four reference images. This bot sends one source image. The source image must be smaller than 512×512 pixels for this model. See https://developers.cloudflare.com/changelog/post/2026-01-15-flux-2-klein-4b-workers-ai/.
- Fallback provider: AI Horde, a community-powered service using volunteer GPU workers.
- API: `https://aihorde.net/api/v2`
- The default anonymous API key is `0000000000`; no OpenAI API key or paid OpenAI billing is required.
- Anonymous requests have the lowest queue priority. Waiting time and availability depend on volunteer workers, and requests can fail or expire when compatible workers are unavailable.
- Registering for a free AI Horde account and setting `HORDE_API_KEY` may improve queue priority. Kudos/worker contribution affect priority.
- The bot uses img2img with a moderate denoising strength to preserve the uploaded photo's composition and identity as much as the selected model allows. Results vary by model and worker.

## Environment variables

- `BOT_TOKEN`: Telegram bot token from BotFather
- `CLOUDFLARE_IMAGE_WORKER_URL`: optional secured Cloudflare Worker endpoint for the fast primary model
- `CLOUDFLARE_IMAGE_WORKER_SECRET`: shared secret matching the Worker secret binding
- `HORDE_API_KEY`: optional AI Horde API key; defaults to anonymous `0000000000`
- `HORDE_MAX_WAIT_SECONDS`: maximum queue wait, default 900 seconds
- `SUPPORT_USERNAME`: support Telegram username (default: `akifahmmed12_2_0`)

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill in BOT_TOKEN; HORDE_API_KEY is optional
python bot.py
```

## Deploy on Render

This repository includes a Render Blueprint. Set `BOT_TOKEN` as a secret environment variable. `CLOUDFLARE_IMAGE_WORKER_URL` and `CLOUDFLARE_IMAGE_WORKER_SECRET` enable the fast primary model; configure the same secret in the Cloudflare Worker and Render service. AI Horde remains the automatic fallback and works anonymously by default. Never commit real tokens or API keys to GitHub.

## Required channel setup

Make the bot an administrator in all three required channels so Telegram membership checks can work:
- https://t.me/GEN_Z_TEAM_BD
- https://t.me/viral_tranding_video
- https://t.me/SM_TEAM_BD

## Behavior and limitations

- The bot generates/edits the photo first, then checks membership. If channels are missing, it holds the generated image for verification and sends that same generated image after the user joins.
- Pending images are held in process memory for up to 20 minutes. A Render restart clears pending images; durable storage has not yet been configured.
- Per-user processing is serialized to prevent overlapping photo jobs.
- Photos and image documents up to 20 MB are accepted.
- Telegram ReplyKeyboard buttons do not reliably support per-button colors. Button order and labels are implemented, but colors cannot be guaranteed on every Telegram client.
- Cloudflare Workers AI has account-level usage limits and may incur charges if usage exceeds the free allocation or account plan limits; check current pricing before scaling. AI Horde fallback speed depends on volunteer GPU availability and queue capacity.
- The bot is not affiliated with or endorsed by Studio Ghibli and does not use a Studio Ghibli API.
