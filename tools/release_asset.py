#!/usr/bin/env python3
"""Attach a rendered mp4 to the unit's GitHub Release and record the public URL in the chapter's meta.json.

  python tools/release_asset.py <code> <path-to.mp4> [--subject math] [--repo bagrut-bedaka/videos]

Needs the `gh` CLI with a token that can write releases (in Actions: GITHUB_TOKEN with contents: write).
One release per unit, tag = meta.release_tag (e.g. math-u04). Asset name = <code>.mp4; a published asset is
never overwritten: a re-render uploads <code>-v2.mp4 (-v3 ...). mp4 files are NEVER committed to git.
The asset URL (https://github.com/<repo>/releases/download/<tag>/<asset>) is public and works for Instagram
and TikTok URL pulls. meta.release also keeps bytes and sha256, which publish_cloud.py checks after downloading.
Claude sessions cannot create releases: they hand the mp4 over with skills/bagrut-bedaka/pipeline/deliver.py, and the
workflow `Deliver to Release` (.github/workflows/deliver.yml) runs this script.
"""
import argparse, hashlib, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def gh(*args, check=True):
    return subprocess.run(['gh', *args], capture_output=True, text=True, check=check)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('code'); ap.add_argument('mp4')
    ap.add_argument('--subject', default='math')
    ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', 'bagrut-bedaka/videos'))
    a = ap.parse_args()
    if not os.path.isfile(a.mp4):
        sys.exit(f'no such file: {a.mp4}')
    if os.path.getsize(a.mp4) >= 2 * 1024**3:
        sys.exit('asset must be smaller than 2 GB')
    unit = int(a.code[1:3])
    mp = os.path.join(ROOT, 'content', a.subject, f'u{unit:02d}', a.code, 'meta.json')
    meta = json.load(open(mp, encoding='utf-8'))
    tag = meta['release_tag']
    if gh('release', 'view', tag, '-R', a.repo, check=False).returncode != 0:
        gh('release', 'create', tag, '-R', a.repo, '--title', f'{a.subject} · יחידה {unit}',
           '--notes', 'Rendered videos of this unit (archive). Not source of truth: see content/.')
    existing = {x['name'] for x in json.loads(gh('release', 'view', tag, '-R', a.repo, '--json', 'assets').stdout)['assets']}
    name, v = f'{a.code}.mp4', 1
    while name in existing:
        v += 1; name = f'{a.code}-v{v}.mp4'
    tmp = os.path.join(os.path.dirname(os.path.abspath(a.mp4)), name)
    if tmp != os.path.abspath(a.mp4):
        import shutil; shutil.copyfile(a.mp4, tmp)
    gh('release', 'upload', tag, tmp, '-R', a.repo)
    url = f'https://github.com/{a.repo}/releases/download/{tag}/{name}'
    sha = hashlib.sha256(open(a.mp4, 'rb').read()).hexdigest()
    meta['release'] = {'tag': tag, 'asset': name, 'url': url, 'version': v, 'bytes': os.path.getsize(a.mp4), 'sha256': sha}
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1); f.write('\n')
    print(url)


main()
