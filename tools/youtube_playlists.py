#!/usr/bin/env python3
"""Keep the YouTube playlists (one per level x grade) in line with the course map.

  python tools/youtube_playlists.py [--subject math] [--privacy private|unlisted|public] [--dry-run]

Source of truth: content/<subject>/subject.json `playlists[]` (made by skills/tools/sync_to_videos.py from the curriculum and
the current exam year's mikud) and each chapter's meta.json `youtube.id`. Result: content/<subject>/youtube-playlists.json
({playlist id: {id, url, title, privacy, created_at}}), which this script alone writes.

What a run does:
  1. every playlist in subject.json exists on the channel (created when missing, with --privacy, default `private`);
     title and description are refreshed when they changed. Privacy of an EXISTING playlist changes only when --privacy is given.
  2. membership: each playlist holds exactly the uploaded videos (meta youtube.id) of its chapters, in chapter order.
     A video whose chapter left the playlist (e.g. a new mikud) is removed from it; nothing else on the channel is touched.
--dry-run: no login when the token is missing, nothing written; prints the plan.

Secret: env YT_TOKEN_JSON = content of token_youtube.json (OAuth, scope https://www.googleapis.com/auth/youtube). Never printed.
Quota: creating a playlist or adding/removing an item costs 50 units (daily quota 10,000), listing costs 1.
"""
import argparse, datetime, glob, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://bagrut-bedaka.github.io/videos/'
CHANNEL = 'בגרות בדקה'
GRADE_HE = {10: "י'", 11: 'י"א', 12: 'י"ב'}
SCOPES = ['https://www.googleapis.com/auth/youtube']


def load(p, default=None):
    if not os.path.exists(p):
        return default
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def save(p, obj):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')


def texts(sj, pl):
    label = sj.get('header_label') or sj['name']
    title = f'{label} {pl["level"]} יח"ל · כיתה {GRADE_HE[pl["grade"]]} | {CHANNEL}'
    desc = (f'כל הסרטונים של {label} ל-{pl["level"]} יחידות לימוד, כיתה {GRADE_HE[pl["grade"]]}, לפי סדר הלימוד. '
            f'תוכנית הבחינות {sj.get("exam_year", "")}: נושאים שירדו בשנה הזו לא נמצאים ברשימה.\n\n'
            f'מפת הקורס עם כל הפרקים, הערות מיקוד והתסריטים: {SITE}#/?p={pl["id"]}')
    return title[:150], desc


def desired_videos(base, sj, pl):
    extra = topic_videos(base)
    unit_of = {c: u['number'] for u in sj['units'] for c in u['chapters']}
    out = []
    for code in pl['chapters']:
        m = load(os.path.join(base, f'u{unit_of[code]:02d}', code, 'meta.json'), {})
        vid = (m.get('youtube') or {}).get('id')
        if vid:
            out.append(vid)
        out += extra.get(code, [])
    return out


def topic_videos(base):
    """{chapter code: [video ids]} of uploaded videos outside the course order (unit 90) whose meta.json names the chapter they belong
    to in `topic_of`: they sit right after that chapter."""
    out = {}
    for mp in sorted(glob.glob(os.path.join(base, 'u90', 'u90-e*', 'meta.json'))):
        m = load(mp, {})
        vid = (m.get('youtube') or {}).get('id')
        if vid and m.get('topic_of'):
            out.setdefault(m['topic_of'], []).append(vid)
    return out


def live_config(base):
    """youtube-playlists-live.json: {"playlists": [ids, in the order they are filled], "privacy": "public", "max_adds": 6}, or {} when the
    file is missing (then nothing is synced after an upload). max_adds caps the videos added per run (50 quota units each)."""
    return load(os.path.join(base, 'youtube-playlists-live.json'), {}) or {}


def service():
    tok = os.environ.get('YT_TOKEN_JSON', '').strip()
    if not tok:
        return None
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_info(json.loads(tok), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
    return build('youtube', 'v3', credentials=creds, cache_discovery=False)


RETRY_WAITS = (3, 6, 12, 24)


def public_only(yt, vids):
    """The ids of `vids` that are public on YouTube now, in the same order (an unlisted test or a hidden video stays out)."""
    ok = set()
    for i in range(0, len(vids), 50):
        r = yt.videos().list(part='status', id=','.join(vids[i:i + 50]), maxResults=50).execute()
        ok |= {v['id'] for v in r.get('items', []) if v['status'].get('privacyStatus') == 'public'}
    return [v for v in vids if v in ok]


def add_item(yt, plid, vid, pos):
    """Insert one video. YouTube answers 409 (operation aborted) or 5xx for a moment, above all right after a playlist was made
    (2026-12-24): wait and try again, but first look whether the video went in after all, so it is never added twice."""
    for i in range(len(RETRY_WAITS) + 1):
        try:
            return yt.playlistItems().insert(part='snippet', body={'snippet': {
                'playlistId': plid, 'position': pos,
                'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}).execute()
        except Exception as e:
            status = int(getattr(getattr(e, 'resp', None), 'status', 0) or 0)
            if status not in (409, 500, 502, 503) or i == len(RETRY_WAITS):
                raise
            time.sleep(RETRY_WAITS[i])
            if vid in [v for _, v in list_items(yt, plid)]:
                return None


def list_items(yt, plid):
    items, tok = [], None
    while True:
        r = yt.playlistItems().list(part='id,snippet', playlistId=plid, maxResults=50, pageToken=tok).execute()
        items += [(i['id'], i['snippet']['resourceId'].get('videoId')) for i in r.get('items', [])]
        tok = r.get('nextPageToken')
        if not tok:
            return items


def sync(subject, yt, privacy=None, dry_run=False, root=ROOT, only=None, max_adds=None, new_privacy=None, max_removes=None):
    """One pass of steps 1-2 for a subject. yt = a YouTube service or None (dry run). Returns a list of errors.
    Also called by skills/bagrut-bedaka/pipeline/publish_cloud.py right after an upload, with `only` (playlist ids, in that order) and
    max_adds (at most this many videos added in this run; the rest follow in the next runs); new_privacy = privacy of a playlist created now (existing ones keep theirs).
    max_removes: a playlist that would lose more videos than this is left as it is and reported (a wrong id must not empty a playlist).
    Only videos that are public on YouTube right now are added to a public playlist."""
    a = argparse.Namespace(subject=subject, privacy=privacy, dry_run=dry_run)
    base = os.path.join(root, 'content', a.subject)
    sj = load(os.path.join(base, 'subject.json'))
    state_p = os.path.join(base, 'youtube-playlists.json')
    state = load(state_p, {})
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    known = {}
    if yt:
        tok = None
        while True:
            r = yt.playlists().list(part='id,snippet,status', mine=True, maxResults=50, pageToken=tok).execute()
            for p in r.get('items', []):
                known[p['id']] = p
            tok = r.get('nextPageToken')
            if not tok:
                break
        print(f'channel has {len(known)} playlists')

    changed, errors, adds, fresh = False, [], 0, set()
    pls = sj['playlists']
    if only is not None:
        by = {p['id']: p for p in pls}
        pls = [by[i] for i in only if i in by]
    for pl in pls:
        title, desc = texts(sj, pl)
        rec = state.get(pl['id'])
        if rec and yt and rec['id'] not in known:
            errors.append(f'{pl["id"]}: playlist {rec["id"]} is not on the channel any more (deleted?). '
                          'Remove its entry from youtube-playlists.json to create a new one.')
            continue
        if not rec:
            privacy = a.privacy or new_privacy or 'private'
            if a.dry_run:
                print(f'+ would create {pl["id"]} ({privacy}): {title}')
                continue
            body = {'snippet': {'title': title, 'description': desc, 'defaultLanguage': 'he'},
                    'status': {'privacyStatus': privacy}}
            r = yt.playlists().insert(part='snippet,status', body=body).execute()
            rec = state[pl['id']] = {'id': r['id'], 'url': f'https://www.youtube.com/playlist?list={r["id"]}',
                                     'title': title, 'privacy': privacy, 'created_at': now}
            known[r['id']] = r
            fresh.add(r['id'])
            save(state_p, state)       # at once: a failure below must not lead to a second playlist next time
            changed = True
            print(f'+ created {pl["id"]}: {rec["url"]} ({privacy})')
        elif yt:
            cur = known[rec['id']]
            want_priv = a.privacy or cur['status']['privacyStatus']
            if (cur['snippet']['title'], cur['snippet'].get('description', ''), cur['status']['privacyStatus']) != (title, desc, want_priv):
                if a.dry_run:
                    print(f'~ would update {pl["id"]} (title/description/privacy {want_priv})')
                else:
                    yt.playlists().update(part='snippet,status', body={
                        'id': rec['id'], 'snippet': {'title': title, 'description': desc, 'defaultLanguage': 'he'},
                        'status': {'privacyStatus': want_priv}}).execute()
                    print(f'~ updated {pl["id"]}')
            if (rec.get('title'), rec.get('privacy')) != (title, want_priv):
                rec.update(title=title, privacy=want_priv)
                changed = True

        want = desired_videos(base, sj, pl)
        if not yt or not rec:
            if want:
                print(f'  {pl["id"]}: {len(want)} uploaded videos to place (needs login)')
            continue
        have = [] if rec['id'] in fresh else list_items(yt, rec['id'])       # a playlist made a second ago can still answer 404
        if rec.get('privacy') == 'public':
            want = public_only(yt, want)
        gone = [v for _, v in have if v not in want]
        if max_removes is not None and len(gone) > max_removes:
            errors.append(f'{pl["id"]}: {len(gone)} videos would be removed (limit {max_removes}), left as it is: check youtube-playlists.json')
            continue
        for item_id, vid in have:
            if vid not in want:
                if a.dry_run:
                    print(f'  - would remove {vid} from {pl["id"]}')
                else:
                    yt.playlistItems().delete(id=item_id).execute()
                    print(f'  - removed {vid} from {pl["id"]}')
        present = [v for _, v in have if v in want]
        for i, vid in enumerate(want):
            if vid in present:
                continue
            if max_adds is not None and adds >= max_adds:
                print(f'  {pl["id"]}: stopped at {max_adds} additions in this run, the rest follow after the next upload')
                break
            adds += 1
            pos = sum(1 for v in want[:i] if v in present)
            if a.dry_run:
                print(f'  + would add {vid} to {pl["id"]} at {pos}')
            else:
                add_item(yt, rec['id'], vid, pos)
                print(f'  + added {vid} to {pl["id"]} at {pos}')
            present.insert(pos, vid)

    stale = sorted(set(state) - {p['id'] for p in sj['playlists']})
    if stale:
        print('note: in youtube-playlists.json but no longer in subject.json (left on YouTube, not deleted): ' + ', '.join(stale))
    if changed and not a.dry_run:
        save(state_p, state)
        print(f'wrote {os.path.relpath(state_p, root)}')
    for e in errors:
        print('ERROR ' + e)
    return errors


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--subject', default='math')
    ap.add_argument('--privacy', choices=['private', 'unlisted', 'public'],
                    help='privacy for new playlists (default private) and, when given, for existing ones too')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    yt = service()
    if yt is None and not a.dry_run:
        sys.exit('secret YT_TOKEN_JSON is missing (videos repo Settings > Secrets and variables > Actions)')
    sys.exit(1 if sync(a.subject, yt, a.privacy, a.dry_run) else 0)


if __name__ == '__main__':
    main()
