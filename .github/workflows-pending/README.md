# Parked workflows (inactive)

GitHub ignores this folder. Still parked after the 2026-11-30 adaptation:

- `narration.yml` (Gemini voice): still commits `voice.wav` into git under `work/<id>/voice/`, which this repo forbids, and
  still assumes `dev`. Needs a decision on where narration audio lives (a Release asset like the mp4 is the likely answer)
  before it moves to `.github/workflows/`.
- `tiktok-login.yml`: TikTok comes later (owner 2026-11-30); needs `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET`.

Active now (`.github/workflows/`): `deliver.yml` (mp4 → unit Release), `upload-youtube.yml`, `update-youtube-description.yml`,
`youtube-playlists.yml`, plus `check-data.yml` and `pages.yml`.
