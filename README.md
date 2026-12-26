# בגרות בדקה

סרטון קצר של דקה לכל נושא בבגרות. מתחילים במתמטיקה.

**[מפת הקורס: כל הנושאים והפרקים לפי רמה וכיתה](https://bagrut-bedaka.github.io/videos/)**

## איך משתמשים
1. נכנסים למפת הקורס ובוחרים רמה וכיתה (3, 4 או 5 יח"ל, כיתה י', י"א או י"ב).
2. רואים את היחידות והפרקים שלכם, ופותחים פרק לצפייה בסרטון.
3. מגיעים מסרטון ביוטיוב? הקישור בתיאור מוביל ישר לדף הפרק, עם הערות מיקוד, התסריט והפרק הבא.

## מה במאגר
- `content/<מקצוע>/uNN/uNN-eMM/` : לכל פרק קובץ `meta.json` (כותרת, רמות, מיקוד, מצב ופרסום), ובהמשך `script.md` עם התסריט.
- `docs/` : אתר מפת הקורס (GitHub Pages).
- סרטוני ה-mp4 נשמרים כנכסי Release, אחד ליחידה, ולא בקוד.

נמצאה טעות בתוכן? [פתחו דיווח](https://github.com/bagrut-bedaka/videos/issues).

---

## For maintainers
- Structure (units, titles, levels, mikud) is edited in the private `skills` repo and pushed here with `tools/sync_to_videos.py`; state (status, URLs, scores) lives only here. See `skills/docs/DATA-MODEL.md`.
- Work goes to `dev` by PR; `main` (the live site) is updated from `dev` when the owner asks.
- `python tools/build_site_data.py` regenerates `docs/data/*.json`; CI (`check-data.yml`) fails when it is stale or when media files are committed.
- **Videos are never kept in git.** Each unit has a Release (tag `math-u04`); a chapter's mp4 is an asset of it, recorded in `meta.json` `release` (url, bytes, sha256). A Claude session hands an mp4 over with `skills/bagrut-bedaka/pipeline/deliver.py`: one `inbox:` commit on its own branch, then the workflow **Deliver to Release** uploads it (`tools/release_asset.py`) and drops that commit, so the file is in no branch history.
- **Upload to YouTube** (parked in `.github/workflows-pending/`, OFF until `YOUTUBE_ENABLED=true` and moved) (`upload-youtube.yml`) publishes one delivered chapter (texts in `post.json`), places it in its playlists and commits the ids back. **Update YouTube description** re-applies `post.json` texts.
- **YouTube playlists** (parked, OFF; `youtube-playlists.yml`, `tools/youtube_playlists.py`): the 9 level × grade playlists follow `content/<subject>/subject.json` (map + current mikud); ids in `content/<subject>/youtube-playlists.json`. Runs on every structure change on `dev`. New playlists are private until the owner makes them public (Run workflow, privacy=public).
- Parked: `.github/workflows-pending/` (YouTube upload/description/playlists, narration, TikTok login).
- **TikTok and Instagram** (`social-post.yml`, `tools/social_post.py`): after a chapter is public on YouTube, its 3D film goes to both through Buffer, in course order and never twice. OFF until `enabled` is true in `production/social.json`; what was posted is in `production/social-state.json`. Secret: `BUFFER_API_KEY`. Tests: `python tools/test_social_post.py`.
- Secrets and one-time setup: `skills/SETUP.md`. No secret ever goes into this public repo.
