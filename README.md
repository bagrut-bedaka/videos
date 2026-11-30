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
- `python tools/build_site_data.py` regenerates `docs/data/*.json`; CI (`check-data.yml`) fails when it is stale or when media files are committed.
- `tools/release_asset.py <code> <mp4>` attaches a render to the unit Release and records its URL.
- Publishing workflows adapted from the inherited pipeline are parked in `.github/workflows-pending/` (not active; they still assume an `mp4` in git and a `dev` branch). See `skills/docs/ADAPTATION.md`.
- Secrets and one-time setup: `skills/SETUP.md`. No secret ever goes into this public repo.
