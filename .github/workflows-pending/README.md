# Parked workflows (inactive)

GitHub ignores this folder. These are the Dakademia workflows with only names and repo paths replaced. Do **not** move them into `.github/workflows/` before the changes in `skills/docs/ADAPTATION.md` (items 1, 2, 7, 8) are done:

- they read `<course>/uNN-eNN.mp4` from git; here the mp4 is a Release asset (`tools/release_asset.py`);
- they check out and push the `dev` branch;
- `upload-youtube.yml` has a placeholder `IG_USER_ID`, and its guards (auto-release at score 95, one upload per hour 10:00-21:00 Israel, course order) are Dakademia decisions the owner has not yet confirmed for Bagrut Bedaka;
- `narration.yml` needs `GEMINI_API_KEY`; `tiktok-login.yml` needs TikTok app keys.
