# SM GHIBLI AI BOT

Telegram photo-editing bot with five styles:
- Ghibli-inspired hand-painted fantasy animation aesthetic (original artwork, not an official Studio Ghibli product)
- 3D Anime
- Watercolor
- Fantasy
- Chibi

The bot sends the user's uploaded image to AI Horde using image-to-image (img2img), then returns the generated result. Prompts prioritize the same person's recognizable face, facial structure, skin tone, hair, clothing, pose, and framing. Image models can still alter details; a perfect identity match is not guaranteed.

## Image generation provider

- Provider: AI Horde, a community-powered service using volunteer GPU workers.
- API: `https://aihorde.net/api/v2`
- The default anonymous API key is `0000000000`; no OpenAI API key or paid OpenAI billing is required.
- Anonymous requests have the lowest queue priority. Waiting time and availability depend on volunteer workers, and requests can fail or expire when compatible workers are unavailable.
- Registering for a free AI Horde account and setting `HORDE_API_KEY` may improve queue priority. Kudos/worker contribution affect priority.
- The bot uses img2img with a moderate denoising strength to preserve the uploaded photo's composition and identity as much as the selected model allows. Results vary by model and worker.

## Environment variables

- `BOT_TOKEN`: Telegram bot token from BotFather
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

This repository includes a Render Blueprint. Set `BOT_TOKEN` as a secret environment variable. `HORDE_API_KEY` is optional; the bot works anonymously by default. Never commit real tokens or API keys to GitHub.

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
- The service is free to use but is not unlimited or guaranteed to be fast. It depends on volunteer GPU availability and queue capacity.
- The bot is not affiliated with or endorsed by Studio Ghibli and does not use a Studio Ghibli API.
