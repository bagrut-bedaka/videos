#!/usr/bin/env python3
"""Validate content/**/meta.json: required keys, code matches path, known status, playlists exist."""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS = {'pending', 'selected', 'in_progress', 'ready', 'published', 'blocked'}
REQ = ('code', 'id', 'subject', 'unit', 'type', 'title', 'levels', 'playlists', 'status', 'release_tag')
errs = []
for s in sorted(os.listdir(os.path.join(ROOT, 'content'))):
    base = os.path.join(ROOT, 'content', s)
    if not os.path.isdir(base):
        continue
    sj = json.load(open(os.path.join(base, 'subject.json'), encoding='utf-8'))
    pl = {p['id'] for p in sj['playlists']}
    n = 0
    for u in sj['units']:
        for code in u['chapters']:
            p = os.path.join(base, f'u{u["number"]:02d}', code, 'meta.json')
            if not os.path.exists(p):
                errs.append(f'missing {p}'); continue
            m = json.load(open(p, encoding='utf-8')); n += 1
            for k in REQ:
                if k not in m: errs.append(f'{code}: missing key {k}')
            if m.get('code') != code or not re.match(r'^u\d{2}-e\d{2}$', code): errs.append(f'{code}: bad code')
            if m.get('status') not in STATUS: errs.append(f'{code}: bad status {m.get("status")}')
            for x in m.get('playlists', []):
                if x not in pl: errs.append(f'{code}: unknown playlist {x}')
            if m.get('status') == 'published' and not (m.get('youtube') or m.get('instagram') or m.get('tiktok')):
                errs.append(f'{code}: published without a platform URL')
            rel = m.get('release')
            if rel and not str(rel.get('url', '')).startswith('https://github.com/'):
                errs.append(f'{code}: release without a GitHub Release asset URL')
            if m.get('status') in ('ready', 'published') and m.get('type') and not rel:
                errs.append(f'{code}: status {m["status"]} but no release asset')
            # post.json (upload texts) is required once a chapter is ready/published; a delivered-but-pending chapter may still lack it
            if rel and m.get('status') in ('ready', 'published') and not os.path.exists(os.path.join(os.path.dirname(p), 'post.json')):
                errs.append(f'{code}: {m["status"]} without post.json')
    ypl = os.path.join(base, 'youtube-playlists.json')
    if os.path.exists(ypl):
        for k, v in json.load(open(ypl, encoding='utf-8')).items():
            if not (v.get('id') and v.get('privacy') in ('private', 'unlisted', 'public')):
                errs.append(f'youtube-playlists.json: bad entry {k}')
    print(f'{s}: {n} chapters checked')
if errs:
    print('\n'.join(errs)); sys.exit(1)
