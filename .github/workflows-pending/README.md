# Parked workflows (inactive)

GitHub ignores this folder. Still parked after the 2026-11-30 adaptation:

- `narration.yml` (Gemini voice): still commits `voice.wav` into git under `work/<id>/voice/`, which this repo forbids, and
  still assumes `dev`. Needs a decision on where narration audio lives (a Release asset like the mp4 is the likely answer)
  before it moves to `.github/workflows/`.
- `tiktok-login.yml`: TikTok comes later (owner 2026-11-30); needs `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET`.

YouTube (owner 2026-11-30: stays OFF until about 3 videos are reviewed): `upload-youtube.yml`, `update-youtube-description.yml`,
`youtube-playlists.yml` live here, adapted to Release assets and `post.json`. Each job also has `if: vars.YOUTUBE_ENABLED == 'true'`.
To switch on: move the files to `.github/workflows/` AND set the repo variable `YOUTUBE_ENABLED=true`. Until then nothing can run.

Active now (`.github/workflows/`): `deliver.yml` (mp4 -> unit Release via `inbox:` commit), `narrate.yml`, `voice-ab*.yml`, `check-data.yml`, `pages.yml`.

Hourly auto-publish: `upload-youtube.yml` has a `schedule` that runs only with `YOUTUBE_ENABLED=true` AND `YOUTUBE_AUTO=true`; it uploads the chapter chosen by `next_chapter.py` (first not-uploaded chapter in course order, only if eligible), private unless `YOUTUBE_PUBLIC=true`. See skills `docs/AUTO-LOOP.md`.
