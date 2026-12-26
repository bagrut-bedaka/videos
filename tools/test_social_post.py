"""python -m unittest tools/test_social_post.py   (a pretend Buffer; no network, nothing is posted)"""
import contextlib
import datetime
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import social_post as S  # noqa: E402

NOW = datetime.datetime(2026, 12, 28, 10, 0, tzinfo=datetime.timezone.utc)
FILM = b'film'
SHA = hashlib.sha256(FILM).hexdigest()
KEY = 'secret-key-1'


class Reply(io.BytesIO):
    def __init__(self, body, status=200):
        super().__init__(body)
        self.status = status


class Fake:
    """Answers as Buffer documents it; `create` and `ended` are what a test wants to happen."""
    def __init__(self, create=None, ended=('sent', None), handle='brand', upload=201, **channel):
        self.create, self.ended, self.upload, self.posts, self.urls = create, ended, upload, [], []
        self.chan = {'id': 'c1', 'name': handle, 'displayName': '', 'isDisconnected': False, 'isLocked': False, **channel}

    def open(self, req, timeout=0):
        self.urls.append(req.full_url)
        assert req.get_header('Authorization') == 'Bearer ' + KEY
        if req.full_url == S.UPLOAD:
            if self.upload != 201:
                raise urllib.error.HTTPError(req.full_url, self.upload, 'no', {}, io.BytesIO(KEY.encode()))
            assert req.data == FILM
            return Reply(b'{"id": "a1", "status": "ready"}', 201)
        d = json.loads(req.data)
        q, i = d['query'], d['variables'].get('i')
        if 'account' in q:
            r = {'account': {'organizations': [{'id': 'o1'}]}}
        elif 'channels' in q:
            r = {'channels': [{**self.chan, 'service': n} for n in S.NETWORKS]}
        elif 'createPost' in q:
            self.posts.append(i)
            if isinstance(self.create, Exception):
                raise self.create
            r = {'createPost': self.create or {'__typename': 'PostActionSuccess', 'post': {'id': 'p1', 'status': 'sending'}}}
        else:
            st, err = self.ended
            r = {'post': {'id': 'p1', 'status': st, 'externalLink': 'https://t/1' if st == 'sent' else None, 'error': {'message': err} if err else None}}
        return Reply(json.dumps({'data': r}).encode())


def chapter(sha=SHA, look='object', **k):
    return {'look': {'style': look, 'mp4_sha256': sha}, 'youtube': {'title': 'שאלה גדולה מאוד #shorts', 'description': 'הסבר ארוך\nhttps://x.y\n#א #ב #ג #ד #ה #ו #shorts'}, **k}


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = t.name
        for name, val in (('utcnow', lambda: NOW), ('fetch', self.fetch)):
            old = getattr(S, name)
            setattr(S, name, val)
            self.addCleanup(setattr, S, name, old)
        old_sleep = S.time.sleep
        S.time.sleep = lambda s: None
        self.addCleanup(setattr, S.time, 'sleep', old_sleep)
        self.cfg = {'channel': 'dakademia', 'repo': 'a/b', 'ai_label': True, 'networks': {
            n: {'enabled': n == 'tiktok', 'handle': 'brand', 'start_from': 'u07-e00', 'per_day': 2, 'gap_minutes': 55, 'hours': [7, 22]} for n in S.NETWORKS}}
        self.state = {}
        S.save(os.path.join(self.root, S.LEDGER), {'networks': {}})
        self.film('u07-e00')
        self.film('u07-e01')

    @staticmethod
    def fetch(film, folder):
        p = os.path.join(folder, 'f')
        with open(p, 'wb') as f:
            f.write(FILM)
        return p

    def film(self, code, yt='uploaded', at='2026-12-26T10:00:00Z', data=None, course='discrete-math', **plat):
        self.state[f'{course}/{code}'] = {'platforms': {'youtube': {'status': yt, 'at': at}, **plat}}
        S.save(os.path.join(self.root, course, code + '.json'), data or chapter())

    def go(self, what='run', fake=None, **over):
        S.save(os.path.join(self.root, 'publish-state.json'), {'videos': self.state})
        S.save(os.path.join(self.root, S.CONFIG), {**self.cfg, **over})
        self.fake = fake or Fake()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = S.main(['--root', self.root, what], buf=S.Buffer(KEY, self.fake))
        self.out = out.getvalue()
        self.assertNotIn(KEY, self.out)
        return rc

    def led(self, net='tiktok'):
        return S.load(os.path.join(self.root, S.LEDGER))['networks'].get(net, {})


class Rules(Base):
    def test_posts_once_in_order_and_records(self):
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.led()['discrete-math/u07-e00']['status'], 'sent')
        p = self.fake.posts[0]
        self.assertEqual((p['mode'], p['saveToDraft'], p['metadata']), ('shareNow', False, {'tiktok': {'isAiGenerated': True}}))
        self.assertEqual(self.led('instagram'), {})                        # that switch is off
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.fake.posts, [])                              # too soon
        S.utcnow = lambda: NOW + datetime.timedelta(hours=1)
        self.go()
        self.assertEqual(list(self.led()), ['discrete-math/u07-e00', 'discrete-math/u07-e01'])
        S.utcnow = lambda: NOW + datetime.timedelta(hours=2)
        self.film('u07-e02')
        self.go()
        self.assertEqual(self.fake.posts, [])                              # two a day
        S.utcnow = lambda: NOW + datetime.timedelta(hours=26)
        self.go()
        self.assertEqual(len(self.fake.posts), 1)

    def test_switch_off(self):
        self.cfg['networks']['tiktok']['enabled'] = 'true'                 # only a real true counts
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.fake.urls, [])

    def test_never_flat_private_future_riddle_early_or_known(self):
        self.state.clear()
        self.film('u07-e01', yt='staged')
        self.film('u07-e02', at='2027-01-01T10:00:00Z')
        self.film('u07-e03', tiktok={'status': 'under_review'})
        self.film('u06-e13')
        self.film('u90-e01')
        self.film('u90-e02', course='pilots')
        self.go()
        self.assertEqual(self.fake.posts, [])
        self.assertIn('there already', self.out)

    def test_a_chapter_that_is_not_3d_is_not_jumped_over(self):
        for data in (chapter(look='flat'), chapter(sha=''), chapter(sha='0' * 64)):
            self.film('u07-e00', data=data)
            self.state['discrete-math/u07-e00']['platforms']['youtube']['sha256'] = SHA
            self.assertEqual(self.go(), 1)
            self.assertEqual(self.fake.posts, [])

    def test_no_ledger_no_run(self):
        os.remove(os.path.join(self.root, S.LEDGER))
        self.assertEqual(self.go(), 1)
        self.assertEqual(self.fake.urls, [])

    def test_new_version_is_the_same_chapter(self):
        self.go()
        self.film('u07-e00-v2', at='2026-12-27T10:00:00Z')
        S.utcnow = lambda: NOW + datetime.timedelta(hours=1)
        self.go()
        self.assertIn('discrete-math/u07-e01', self.led())
        self.assertNotIn('discrete-math/u07-e00-v2', self.led())

    def test_unknown_end_is_never_sent_again(self):
        late = urllib.error.HTTPError('u', 408, 'late', {}, io.BytesIO(b''))
        for bad in (TimeoutError(), late, {'__typename': 'UnexpectedError', 'message': 'x'}, {'__typename': 'RestProxyError', 'message': 'x'}):
            with self.subTest(bad):
                S.save(os.path.join(self.root, S.LEDGER), {'networks': {}})
                self.assertEqual(self.go(fake=Fake(create=bad)), 1)
                self.assertEqual(self.led()['discrete-math/u07-e00']['status'], 'unknown')
                self.assertEqual(self.go(), 1)
                self.assertEqual(self.fake.posts, [])

    def test_run_that_died_after_the_claim(self):
        S.save(os.path.join(self.root, S.LEDGER), {'networks': {'tiktok': {'discrete-math/u07-e00': {'status': 'sending', 'tries': 1, 'at': S.stamp(NOW)}}}})
        self.assertEqual(self.go(), 1)
        self.assertEqual(self.fake.posts, [])

    def test_claim_is_recorded_before_the_post(self):
        seen = []

        class F(Fake):
            def open(f, req, timeout=0):
                if b'createPost' in (req.data or b''):
                    seen.append(self.led()['discrete-math/u07-e00']['status'])
                return Fake.open(f, req, timeout)
        self.go(fake=F())
        self.assertEqual(seen, ['sending'])

    def test_clear_no_is_tried_three_times(self):
        no = {'__typename': 'InvalidInputError', 'message': 'bad'}
        for n in range(3):
            self.assertEqual(self.go(fake=Fake(create=no)), 1)
            self.assertEqual(len(self.fake.posts), 1)
        self.assertEqual(self.go(), 1)
        self.assertEqual(self.fake.posts, [])
        self.assertIn('failed 3 times', self.out)

    def test_wrong_account_disconnected_or_upload_refused(self):
        for f in (Fake(handle='other_brand'), Fake(isDisconnected=True), Fake(isLocked=True), Fake(upload=403)):
            self.assertEqual(self.go(fake=f), 1)
            self.assertEqual(self.fake.posts, [])
            S.save(os.path.join(self.root, S.LEDGER), {'networks': {}})

    def test_late_error_and_late_success(self):
        self.go(fake=Fake(ended=('sending', None)))
        self.assertEqual(self.led()['discrete-math/u07-e00']['status'], 'submitted')
        S.utcnow = lambda: NOW + datetime.timedelta(hours=1)
        self.go(fake=Fake(ended=('sending', None)))
        self.assertEqual(self.fake.posts, [])                              # waits, no second film
        self.assertEqual(self.go(fake=Fake(ended=('error', 'TikTok said no'))), 1)
        self.assertEqual(self.led()['discrete-math/u07-e00']['status'], 'unknown')
        self.assertEqual(self.go(), 1)
        self.assertEqual(self.fake.posts, [])                              # it may be up after all: a person looks first

    def test_error_while_it_ran_is_not_a_no(self):
        for err, kind in (({'message': 'x', 'path': ['createPost'], 'extensions': {'code': 'NOT_FOUND'}}, S.Unknown),
                          ({'message': 'x', 'extensions': {'code': 'UNAUTHORIZED'}}, S.Refused), ({'message': 'x'}, S.Unknown)):
            b = S.Buffer(KEY, type('O', (), {'open': lambda s, r, timeout=0: Reply(json.dumps({'errors': [err]}).encode())})())
            with self.assertRaises(kind):
                b.gql('q')

    def test_night(self):
        S.utcnow = lambda: NOW.replace(hour=22)
        self.go()
        self.assertEqual(self.fake.posts, [])

    def test_draft_and_check_write_nothing(self):
        for w in ('check', 'plan'):
            self.assertEqual(self.go(w), 0)
            self.assertEqual(self.fake.posts, [])
        self.go('draft')
        self.assertTrue(self.fake.posts and all(p['saveToDraft'] and p['mode'] == 'addToQueue' for p in self.fake.posts))
        self.assertEqual(self.led(), {})


class Parts(unittest.TestCase):
    def test_caption(self):
        t = S.caption({'post': chapter()}, 'tiktok')
        self.assertEqual(t, 'שאלה גדולה מאוד\n\nהסבר ארוך\n#א #ב #ג #ד #ה')
        with self.assertRaises(S.Refused):
            S.caption({'post': {}}, 'tiktok')

    def test_file_must_be_the_proven_one(self):
        op = lambda url, timeout=0: Reply(FILM)                            # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            S.fetch({'url': 'u', 'sha256': SHA}, d, op)
            with self.assertRaises(S.Refused):
                S.fetch({'url': 'u', 'sha256': '0' * 64}, d, op)

    def test_no_redirect_with_the_key(self):
        self.assertIsNone(S.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://evil'))

    def test_bagrut_film(self):
        qa = {'look': 'real', 'final_sha256': SHA, 'checks': {k: True for k in S.LOOK_CHECKS}}
        rel = {'sha256': SHA, 'url': 'https://github.com/a/b/releases/download/t/f.mp4'}
        for change, ok in (({}, True), ({'qa': {**qa, 'look': None}}, False), ({'qa': {**qa, 'final_sha256': 'x'}}, False),
                           ({'qa': {**qa, 'checks': {}}}, False), ({'release': {**rel, 'url': 'https://evil/f.mp4'}}, False)):
            with tempfile.TemporaryDirectory() as d:
                S.save(os.path.join(d, 'content/math/u07/u07-e15/meta.json'), {'qa': qa, 'release': rel, **change})
                self.assertEqual(bool(S.bagrut_film(d, 'u07-e15', 'a/b')), ok, change)


if __name__ == '__main__':
    unittest.main()
