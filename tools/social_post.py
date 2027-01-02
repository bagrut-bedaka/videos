#!/usr/bin/env python3
"""TikTok and Instagram: after a chapter is PUBLIC on YouTube, post the same 3D film there too, by itself, through Buffer.

This file is the same in bagrut-bedaka/videos and dakademia/dakademia-videos; what differs is production/social.json.
Why Buffer: an app of our own may only post privately on TikTok until TikTok audits it, and its guidelines do not accept a tool that uploads
to accounts its owner manages. Buffer is an approved partner, has a lasting API key, and serves Instagram too.

  python tools/social_post.py --root . check                 login, channels, what is next; writes and posts nothing
  python tools/social_post.py --root . plan                  what is next, without network or key
  python tools/social_post.py --root . draft --network tiktok   the next film as a DRAFT inside Buffer (nobody sees it)
  python tools/social_post.py --root . run --push            the scheduled run: posts at most one film per network

What may be posted (nothing opens these, there is no force flag):
  public   the chapter is `uploaded` on YouTube in publish-state.json and its time has passed
  3D       the file is the one that was proven a 3D film (sha256), never the flat look; the bytes sent are checked against it
  order    course order, from `start_from`; a chapter waits until every earlier one was posted, and a public chapter that is not a proven 3D
           film stops the network instead of being jumped over. Riddles (pilots, unit 90) are never posted
  once     the ledger production/social-state.json is pushed BEFORE the call. A call whose end is unknown, and a post
           that Buffer took and then reports as failed, stop that network until someone looked: never sent again by itself
  switch   `enabled` of the network in production/social.json; off = nothing is posted. Turned on only on the owner's word
Secret: env BUFFER_API_KEY. It goes only to api.buffer.com and uploads.buffer.com, redirects are refused, and it is never printed.
Exit code 1 = something needs a look (the run turns red and GitHub mails the owner of the repository).
"""
import argparse
import base64
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

API = 'https://api.buffer.com'
UPLOAD = 'https://uploads.buffer.com/uploads'
IL = ZoneInfo('Asia/Jerusalem')
NETWORKS = ('tiktok', 'instagram')
CONFIG, LEDGER = 'production/social.json', 'production/social-state.json'
MAX_FILE = 100 * 1000 * 1000        # Buffer: one request up to 100 MB
MAX_TEXT, MAX_TAGS = 2200, 5        # Buffer: TikTok and Instagram take at most five hashtags
MAX_TRIES = 3
DRAFT = '[טיוטת בדיקה, לא לפרסם] '
LOOK_CHECKS = ('format', 'motion', 'frames', 'picture', 'cameras', 'loop', 'audio', 'math_verify', 'scene')
CODE_RE = re.compile(r'^u(\d{2})-e(\d{2})(?:-v\d+)?$')
SHA_RE = re.compile(r'^[0-9a-f]{64}$')


class Refused(Exception):
    """A clear no: nothing was posted, so it may be tried again."""


class Unknown(Exception):
    """The call may have worked. Never sent again by itself."""


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(t=None):
    return (t or utcnow()).strftime('%Y-%m-%dT%H:%M:%SZ')


def when(text):
    try:
        return datetime.datetime.strptime(str(text), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def load(path, default=None):
    if not os.path.isfile(path):
        return default
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write('\n')


# ---------------------------------------------------------------- the films of the two repositories
def key_of(code):
    m = CODE_RE.match(code)
    return (int(m.group(1)), int(m.group(2))) if m else None


def bagrut_film(root, code, repo):
    base = os.path.join(root, 'content', 'math', code[:3], code)
    meta = load(os.path.join(base, 'meta.json')) or {}
    rel, qa = meta.get('release') or {}, meta.get('qa') or {}
    sha = str(rel.get('sha256') or '')
    checks = qa.get('checks') or {}
    if qa.get('look') != 'real' or any(checks.get(k) is not True for k in LOOK_CHECKS) or qa.get('final_sha256') != sha:
        return None
    url = str(rel.get('url') or '')
    if not url.startswith(f'https://github.com/{repo}/releases/download/'):
        return None
    return {'sha256': sha, 'url': url, 'post': load(os.path.join(base, 'post.json')) or {}}


def dakademia_film(root, code, repo):
    d = load(os.path.join(root, 'discrete-math', code + '.json')) or {}
    look = d.get('look') if isinstance(d.get('look'), dict) else {}
    if look.get('style') != 'object':
        return None
    return {'sha256': str(look.get('mp4_sha256') or ''), 'post': d,
            'url': f'https://raw.githubusercontent.com/{repo}/dev/discrete-math/{code}.mp4'}


ADAPTERS = {'bagrut': ('math', bagrut_film), 'dakademia': ('discrete-math', dakademia_film)}


def films(root, cfg, now):
    """Every chapter that is public on YouTube, in course order: [(key, name, film)]; film None = not proven 3D, or not the published file."""
    course, read = ADAPTERS[cfg['channel']]
    state = (load(os.path.join(root, 'publish-state.json')) or {}).get('videos', {})
    out = {}
    for name, v in state.items():
        c, _, code = name.partition('/')
        k = key_of(code)
        yt = ((v.get('platforms') or {}).get('youtube') or {})
        at = when(yt.get('at'))
        if c != course or not k or k[0] >= 90 or yt.get('status') != 'uploaded' or not at or at > now:
            continue
        film = read(root, code, cfg['repo'])
        if film and (not SHA_RE.match(film['sha256']) or yt.get('sha256', film['sha256']) != film['sha256']):
            film = None
        if k not in out or at > out[k][0]:                     # a corrected version of the same chapter counts as that chapter
            out[k] = (at, name, film)
    return [(k, n, f) for k, (_, n, f) in sorted(out.items())]


def public_elsewhere(root, course, k, net):
    """Posted there in the past, by hand or by the old workflows."""
    for name, v in (load(os.path.join(root, 'publish-state.json')) or {}).get('videos', {}).items():
        c, _, code = name.partition('/')
        if c == course and key_of(code) == k and ((v.get('platforms') or {}).get(net) or {}).get('status') in ('uploaded', 'under_review'):
            return True
    return False


# ---------------------------------------------------------------- texts
def caption(film, net):
    post = film['post']
    text = str((post.get(net) or {}).get('caption') or '').strip()
    if not text:
        yt = post.get('youtube') or {}
        title = re.sub(r'\s*#shorts\b', '', str(yt.get('title') or ''), flags=re.I).strip()
        text = (title + '\n\n' + str(yt.get('description') or '')).strip()
    text = '\n'.join(l for l in text.split('\n') if not re.search(r'https?://|YouTube|יוטיוב', l, re.I))     # links do not work in a caption
    seen = []

    def tag(m):
        t = m.group(0)
        if t.lower() == '#shorts' or t in seen or len(seen) >= MAX_TAGS:
            return ''
        seen.append(t)
        return t
    text = re.sub(r'#[^\s#]+', tag, text)
    text = re.sub(r'[ \t]{2,}', ' ', re.sub(r'\n{3,}', '\n\n', text)).strip()
    if len(re.sub(r'#\S+', '', text).strip()) < 10:
        raise Refused('the chapter has no text for a caption')
    if len(text.encode('utf-16-le')) // 2 > MAX_TEXT:
        raise Refused('the caption is longer than 2200 characters')
    return text


# ---------------------------------------------------------------- ledger and choice
def entries(ledger, net):
    return ledger.setdefault('networks', {}).setdefault(net, {})


def choose(root, cfg, ledger, net, now, pace=True):
    """(name, film, reason). name '' = nothing to post now. Raises Refused when the network is stuck."""
    c = cfg['networks'][net]
    done = entries(ledger, net)
    for name, e in done.items():
        if e['status'] in ('sending', 'unknown'):
            raise Refused(f"{name}: an earlier call has no known end. Look at the account, then set its status to sent or failed in {LEDGER}")
    if pace:
        h = now.astimezone(IL).hour
        lo, hi = c.get('hours', [7, 22])
        if not lo <= h < hi:
            return '', None, f'outside {lo}:00-{hi}:00 Israel time'
        times = sorted(t for t in (when(e.get('at')) for e in done.values() if e['status'] in ('submitted', 'sent')) if t)
        if times and now - times[-1] < datetime.timedelta(minutes=c.get('gap_minutes', 55)):
            return '', None, 'too soon after the last one'
        if sum(now - t < datetime.timedelta(hours=24) for t in times) >= c.get('per_day', 10):
            return '', None, "the day's number is reached"
    start = key_of(c.get('start_from') or '')
    if not start:
        raise Refused(f'{CONFIG}: networks.{net}.start_from is missing')
    course = ADAPTERS[cfg['channel']][0]
    sent = {key_of(n.partition('/')[2]) for n, e in done.items() if e['status'] in ('submitted', 'sent')}
    for k, name, film in films(root, cfg, now):
        if k < start or k in sent or public_elsewhere(root, course, k, net):
            continue
        if not film:
            raise Refused(f'{name} is public on YouTube but its file is not the proven 3D film, so nothing after it is posted')
        if done.get(name, {}).get('tries', 0) >= MAX_TRIES:
            raise Refused(f"{name} failed {MAX_TRIES} times: {done[name].get('note', '')}")
        return name, film, ''
    return '', None, 'every public 3D chapter is there already'


# ---------------------------------------------------------------- http
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class Buffer:
    def __init__(self, key, opener=OPENER):
        if not key:
            raise Refused('the secret BUFFER_API_KEY is missing (repository Settings > Secrets and variables > Actions)')
        self.key, self.opener = key, opener

    def scrub(self, text):
        return str(text).replace(self.key, '<key>')[:300]

    def http(self, url, data, headers, timeout=60):
        """(status, body). Raises Unknown when no answer came."""
        req = urllib.request.Request(url, data=data, method='POST', headers={'Authorization': 'Bearer ' + self.key, **headers})
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            try:
                return e.code, e.read()
            except Exception:                                                    # noqa: BLE001
                return e.code, b''
        except Exception as e:                                                   # noqa: BLE001 (timeout, reset, dns)
            raise Unknown('no answer from Buffer: ' + type(e).__name__) from None

    def gql(self, query, variables=None):
        st, raw = self.http(API, json.dumps({'query': query, 'variables': variables or {}}).encode(), {'Content-Type': 'application/json'})
        if 400 <= st < 500 and st != 408:
            raise Refused(f'Buffer said no (HTTP {st}): ' + ('the key is not valid any more' if st == 401 else self.scrub(raw.decode('utf-8', 'replace'))))
        try:
            d = json.loads(raw)
        except ValueError:
            raise Unknown(f'an unreadable answer from Buffer (HTTP {st})') from None
        if st != 200:
            raise Unknown(f'Buffer error HTTP {st}')
        errs = d.get('errors') or []
        if errs:
            codes = {str((e.get('extensions') or {}).get('code')) for e in errs}
            text = self.scrub('; '.join(str(e.get('message')) for e in errs))
            # a query that was not valid, or not allowed, did not run; an error with a path came up while it ran
            if not any(e.get('path') for e in errs) and codes <= {'UNAUTHORIZED', 'FORBIDDEN', 'NOT_FOUND', 'GRAPHQL_VALIDATION_FAILED', 'GRAPHQL_PARSE_FAILED', 'BAD_USER_INPUT', 'RATE_LIMIT_EXCEEDED'}:
                raise Refused('Buffer said no: ' + text)
            raise Unknown('Buffer error: ' + text)
        return d.get('data') or {}

    def channel(self, net, handle):
        """The connected channel of exactly this account. Another account is refused, so the two brands can never be mixed up."""
        orgs = (self.gql('query { account { organizations { id } } }').get('account') or {}).get('organizations') or []
        found = []
        for o in orgs:
            q = 'query C($i: ChannelsInput!) { channels(input: $i) { id name service isDisconnected isLocked } }'
            for c in self.gql(q, {'i': {'organizationId': o['id']}}).get('channels') or []:
                if c.get('service') == net:
                    found.append((o['id'], c))
        want = handle.lstrip('@').lower()
        for org, c in found:
            if want == str(c.get('name') or '').lstrip('@').lower():
                if c.get('isDisconnected'):
                    raise Refused(f'{net}: Buffer lost its connection to @{handle}; reconnect it in Buffer')
                if c.get('isLocked'):
                    raise Refused(f'{net}: @{handle} is locked in Buffer (more channels than the plan allows)')
                return org, c['id']
        raise Refused(f"{net}: @{handle} is not connected in Buffer" + (f" (found: {', '.join('@' + str(c.get('name')) for _, c in found)})" if found else ''))

    def upload(self, org, path, filename):
        b64 = lambda s: base64.b64encode(s.encode()).decode()                     # noqa: E731
        with open(path, 'rb') as f:
            data = f.read()
        if len(data) > MAX_FILE:
            raise Refused('the film is over 100 MB')
        try:
            st, raw = self.http(UPLOAD, data, {'Tus-Resumable': '1.0.0', 'Upload-Length': str(len(data)), 'Content-Type': 'application/offset+octet-stream',
                                               'Upload-Metadata': f'filename {b64(filename)},organizationId {b64(org)}'}, timeout=600)
        except Unknown as e:
            raise Refused('upload: ' + str(e)) from None                          # only a file was on its way, no post
        if st != 201:
            raise Refused(f'upload refused (HTTP {st}): ' + self.scrub(raw.decode('utf-8', 'replace')))
        try:
            d = json.loads(raw)
            asset, status = d['id'], d.get('status')
        except (ValueError, KeyError, TypeError):
            raise Refused('upload: an unreadable answer') from None
        wait = 5
        while status == 'processing' and wait <= 60:
            time.sleep(wait)
            wait *= 2
            q = 'query A($i: AssetsInput!) { assets(input: $i) { edges { node { id status } } } }'
            try:
                nodes = [e['node'] for e in self.gql(q, {'i': {'organizationId': org, 'ids': [asset]}})['assets']['edges']]
            except Unknown:
                continue
            status = next((n['status'] for n in nodes if n['id'] == asset), 'failed')
        if status != 'ready':
            raise Refused(f'upload: the film is not ready in Buffer ({status})')
        return asset

    def create(self, net, channel, asset, text, ai_label, draft):
        meta = {'tiktok': {'isAiGenerated': ai_label}} if net == 'tiktok' else {'instagram': {'type': 'reel', 'shouldShareToFeed': True, 'isAiGenerated': ai_label}}
        inp = {'channelId': channel, 'text': text, 'schedulingType': 'automatic', 'needsApproval': False, 'metadata': meta,
               'mode': 'addToQueue' if draft else 'shareNow', 'saveToDraft': bool(draft), 'assets': [{'video': {'id': asset}}]}
        q = ('mutation P($i: CreatePostInput!) { createPost(input: $i) { __typename ... on PostActionSuccess { post { id status } } '
             '... on MutationError { message } } }')
        r = self.gql(q, {'i': inp}).get('createPost') or {}
        if r.get('__typename') == 'PostActionSuccess' and (r.get('post') or {}).get('id'):
            return r['post']['id']
        note = f"{r.get('__typename')}: {self.scrub(r.get('message'))}"
        if r.get('__typename') in ('NotFoundError', 'UnauthorizedError', 'LimitReachedError', 'InvalidInputError'):
            raise Refused(note)
        raise Unknown(note)

    def status(self, post_id):
        q = 'query S($i: PostInput!) { post(input: $i) { id status externalLink error { message } } }'
        p = self.gql(q, {'i': {'id': post_id}}).get('post') or {}
        return p.get('status'), p.get('externalLink'), self.scrub((p.get('error') or {}).get('message') or '')


def fetch(film, folder, opener=urllib.request.urlopen):
    """The public file, checked against the sha256 that was proven. No key is sent here."""
    path = os.path.join(folder, 'film.mp4')
    h, size = hashlib.sha256(), 0
    try:
        with opener(film['url'], timeout=300) as r, open(path, 'wb') as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                size += len(b)
                if size > MAX_FILE:
                    raise Refused('the film is over 100 MB')
                h.update(b)
                f.write(b)
    except (OSError, urllib.error.URLError) as e:
        raise Refused('the film could not be downloaded: ' + type(e).__name__) from None
    if h.hexdigest() != film['sha256']:
        raise Refused('the public file is not the one that was proven a 3D film')
    return path


# ---------------------------------------------------------------- runs
def push(root, message):
    git = lambda *a: subprocess.run(['git', '-C', root, *a], check=True, capture_output=True, text=True)      # noqa: E731
    git('add', LEDGER)
    if subprocess.run(['git', '-C', root, 'diff', '--cached', '--quiet']).returncode == 0:
        return
    git('commit', '-q', '-m', message)
    for i in range(5):
        if subprocess.run(['git', '-C', root, 'push', '-q', 'origin', 'HEAD:dev'], capture_output=True).returncode == 0:
            return
        time.sleep(3 * (i + 1))
        try:
            git('pull', '-q', '--rebase', 'origin', 'dev')
        except subprocess.CalledProcessError:
            subprocess.run(['git', '-C', root, 'rebase', '--abort'], capture_output=True)
            break
    raise Refused('the ledger could not be pushed')


def settle(buf, e, polls=1, wait=10):
    """Ask Buffer how a submitted post ended."""
    for i in range(polls):
        if i:
            time.sleep(wait)
        try:
            st, link, err = buf.status(e['post_id'])
        except (Refused, Unknown) as x:
            e['note'] = str(x)
            continue
        if st == 'sent':
            e.update(status='sent', note='', **({'url': link} if link else {}))
            return
        if st == 'error':
            e.update(status='unknown', note='Buffer took it and then reported: ' + (err or 'an error'))
            return


def post_next(root, cfg, ledger, net, buf, now, record, folder):
    name, film, why = choose(root, cfg, ledger, net, now)
    if not name:
        return f'{net}: nothing now ({why})'
    done = entries(ledger, net)
    e = done.setdefault(name, {'tries': 0})
    e.update(status='failed', tries=e['tries'] + 1, at=stamp(now))
    try:
        text = caption(film, net)
        org, channel = buf.channel(net, cfg['networks'][net]['handle'])
        asset = buf.upload(org, fetch(film, folder), name.partition('/')[2] + '.mp4')
    except (Refused, Unknown) as x:
        e['note'] = str(x)
        record(f'{net}: {name} not posted')
        raise Refused(f'{net}: {name}: {x}') from None
    e.update(status='sending', sha256=film['sha256'], note='')
    record(f'{net}: posting {name}')                     # the claim is public before the post is: a run that dies here is never repeated
    try:
        e['post_id'] = buf.create(net, channel, asset, text, cfg.get('ai_label', True), draft=False)
        e['status'] = 'submitted'
    except Refused as x:
        e.update(status='failed', note=str(x))
    except Unknown as x:
        e.update(status='unknown', note=str(x))
    if e['status'] == 'submitted':
        settle(buf, e, polls=12)
    record(f"{net}: {name} {e['status']}")
    if e['status'] in ('failed', 'unknown'):
        raise Refused(f"{net}: {name} {e['status']}: {e['note']}")
    return f"{net}: {name} {e['status']} {e.get('url', '')}".strip()


def main(argv=None, buf=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', default='.')
    ap.add_argument('what', choices=['check', 'plan', 'draft', 'run'])
    ap.add_argument('--network', choices=NETWORKS)
    ap.add_argument('--push', action='store_true', help='push the ledger to dev (the workflow)')
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    cfg = load(os.path.join(root, CONFIG))
    ledger = load(os.path.join(root, LEDGER))
    if not isinstance((ledger or {}).get('networks'), dict):
        print(f'PROBLEM {LEDGER} is missing or broken: without it a chapter could be posted twice, so nothing runs')
        return 1
    now = utcnow()
    nets = [n for n in NETWORKS if n in cfg['networks'] and a.network in (None, n)]
    lines, bad = [], 0
    if a.what == 'run':
        nets = [n for n in nets if cfg['networks'][n].get('enabled') is True]
        if not nets:
            print('switched off in ' + CONFIG)
            return 0
    if a.what != 'plan' and buf is None:
        try:
            buf = Buffer(os.environ.get('BUFFER_API_KEY', '').strip())
        except Refused as x:
            print('PROBLEM ' + str(x))
            return 1

    def record(message):
        save(os.path.join(root, LEDGER), ledger)
        if a.push:
            push(root, 'Social: ' + message)

    import tempfile
    for net in nets:
        try:
            if a.what == 'run':
                waiting = [(n, e) for n, e in entries(ledger, net).items() if e['status'] == 'submitted']
                for n, e in waiting:
                    settle(buf, e)
                    if e['status'] == 'submitted' and now - (when(e['at']) or now) > datetime.timedelta(hours=3):
                        e.update(status='unknown', note='Buffer still has not finished it')
                    if e['status'] != 'submitted':
                        record(f"{net}: {n} {e['status']}")
                    if e['status'] in ('failed', 'unknown'):
                        raise Refused(f"{net}: {n} {e['status']}: {e['note']}")
                if any(e['status'] == 'submitted' for _, e in waiting):
                    lines.append(f'{net}: the last one is still on its way')
                    continue
                with tempfile.TemporaryDirectory() as tmp:
                    lines.append(post_next(root, cfg, ledger, net, buf, now, record, tmp))
                continue
            name, film, why = choose(root, cfg, ledger, net, now, pace=False)
            on = 'on' if cfg['networks'][net].get('enabled') is True else 'off'
            lines.append(f"{net} ({on}): next is {name or '-'} {('(' + why + ')') if why else ''}".rstrip())
            if name:
                lines.append(caption(film, net))
            if a.what == 'check':
                buf.channel(net, cfg['networks'][net]['handle'])
                lines.append(f"{net}: connected to @{cfg['networks'][net]['handle']}")
            if a.what == 'draft' and name:
                org, channel = buf.channel(net, cfg['networks'][net]['handle'])
                with tempfile.TemporaryDirectory() as tmp:
                    asset = buf.upload(org, fetch(film, tmp), name.partition('/')[2] + '.mp4')
                lines.append(f"{net}: a draft in Buffer, not public: {buf.create(net, channel, asset, DRAFT + caption(film, net), cfg.get('ai_label', True), draft=True)}")
        except (Refused, Unknown) as x:
            bad += 1
            lines.append(f'PROBLEM {x}')
    print('\n'.join(lines))
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as f:
            f.write('\n\n'.join(lines) + '\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
