#!/usr/bin/env python3
"""Aggregate content/<subject>/**/meta.json into docs/data/<subject>.json for the public site.

  python tools/build_site_data.py          # write
  python tools/build_site_data.py --check  # exit 1 if docs/data is out of date (used by CI)

A chapter's script text is shown on the site when content/<subject>/uNN/<code>/script.md exists.
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = '--check' in sys.argv


def build(subject):
    base = os.path.join(ROOT, 'content', subject)
    sj = json.load(open(os.path.join(base, 'subject.json'), encoding='utf-8'))
    chapters = {}
    for u in sj['units']:
        for code in u['chapters']:
            d = os.path.join(base, f'u{u["number"]:02d}', code)
            m = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
            c = {k: m[k] for k in ('code', 'id', 'unit', 'type', 'title', 'levels', 'mikud', 'priority', 'off', 'playlists', 'status')}
            c['youtube'] = m.get('youtube')
            c['instagram'] = m.get('instagram')
            c['tiktok'] = m.get('tiktok')
            c['has_script'] = os.path.exists(os.path.join(d, 'script.md'))
            if c['has_script']:
                c['script'] = open(os.path.join(d, 'script.md'), encoding='utf-8').read().strip()
            chapters[code] = c
    yt = {}
    ypath = os.path.join(base, 'youtube-playlists.json')
    if os.path.exists(ypath):
        yt = json.load(open(ypath, encoding='utf-8'))
    playlists = []
    for p in sj['playlists']:
        r = yt.get(p['id']) or {}
        # a private playlist is useless to viewers: link it only once it is unlisted or public
        playlists.append(p | {'youtube': r['url'] if r.get('privacy') in ('public', 'unlisted') else None})
    return {'subject': {k: sj[k] for k in ('subject_id', 'name', 'header_label', 'exam_year', 'program', 'playlist_rule')},
            'units': sj['units'], 'playlists': playlists, 'chapters': chapters}


def main():
    cdir = os.path.join(ROOT, 'content')
    subjects = sorted(s for s in os.listdir(cdir) if os.path.exists(os.path.join(cdir, s, 'subject.json')))
    out = os.path.join(ROOT, 'docs', 'data')
    os.makedirs(out, exist_ok=True)
    bad = False
    for s in subjects:
        text = json.dumps(build(s), ensure_ascii=False, separators=(',', ':')) + '\n'
        p = os.path.join(out, f'{s}.json')
        if CHECK:
            if not os.path.exists(p) or open(p, encoding='utf-8').read() != text:
                print(f'OUT OF DATE: docs/data/{s}.json (run python tools/build_site_data.py)'); bad = True
        else:
            open(p, 'w', encoding='utf-8').write(text)
            print(f'docs/data/{s}.json  {len(text) >> 10} KB')
    idx = json.dumps({'subjects': subjects}, ensure_ascii=False) + '\n'
    p = os.path.join(out, 'index.json')
    if CHECK:
        if not os.path.exists(p) or open(p, encoding='utf-8').read() != idx:
            print('OUT OF DATE: docs/data/index.json'); bad = True
    else:
        open(p, 'w', encoding='utf-8').write(idx)
    sys.exit(1 if bad else 0)


main()
