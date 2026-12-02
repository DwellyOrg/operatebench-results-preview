import json
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools import build

MODELS = {'gpt-6.2-astra', 'gpt-6.1-sol', 'gpt-6.1-terra', 'gpt-6-astra', 'gpt-6-sol', 'gpt-6-luna'}
FILE = 'OPENAI_SUBSCRIPTIONS_SAME44_FLEET.json'


class SubscriptionFleetTest(unittest.TestCase):
    def test_exact_fleet_is_additive(self):
        # Synthetic rows exercise the private builder only, never persisted to the repository.
        repo = build.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('source', 'tools'):
                shutil.copytree(repo / name, root / name)
            (root / 'LICENSE-DATA').write_bytes((repo / 'LICENSE-DATA').read_bytes())
            with patch.object(build, 'ROOT', root):
                f = root / 'source' / FILE
                f.unlink(missing_ok=True)
                with patch.object(build, 'SUBSCRIPTION_FLEET_DIGEST', None):
                    baseline = build.outputs()
                packet = json.loads(baseline['OPENAI_SUBSCRIPTIONS.json'])
                packet['requested_service_tier'] = 'default'
                packet['observations'] = [dict(model=m, date='2000-01-01', assigned=44, scored=44,
                    goal_completed=1, reliable=0, canonical_decisions=44) for m in sorted(MODELS)]
                raw = json.dumps(packet).encode()
                f.write_bytes(raw)
                with patch.object(build, 'SUBSCRIPTION_FLEET_DIGEST', sha256(raw).hexdigest()):
                    active = build.outputs()
                    with patch('sys.argv', ['build.py']):
                        build.main()
                    with patch('sys.argv', ['build.py', '--check']):
                        build.main()
                self.assertEqual(active[FILE], raw)
                self.assertEqual(active['OPENAI_SUBSCRIPTIONS.json'], baseline['OPENAI_SUBSCRIPTIONS.json'])
                old = json.loads(baseline['MODEL_AVERAGES.json'])
                new = json.loads(active['MODEL_AVERAGES.json'])
                extra = [x for x in new['models'] if x not in old['models']]
                self.assertEqual({x['model'] for x in extra}, {m + '-subs' for m in MODELS})
                self.assertTrue(all(x['average_full_run_estimate'] is None for x in extra))
                self.assertTrue(all(x in new['models'] for x in old['models']))
                self.assertEqual(new['openai_subscription_same44_fleet_provenance']['sha256'], sha256(raw).hexdigest())
                page = active['index.html'].decode()
                with self.subTest(surface='methodology'):
                    historical = page.split('Low reasoning and Standard service tier were requested', 1)
                    self.assertEqual(len(historical), 2)
                    self.assertIn('The GPT-6.2 Sol subscription result is a separate observation',
                                  historical[0].rsplit('<p>', 1)[-1])
                    self.assertIn('default service tier was requested', page.split(f'href="./{FILE}"', 1)[0])
                rows = packet['observations']
                for bad, reason in (
                    (dict(packet, observations=rows[:-1]), 'roster'),
                    (dict(packet, observations=rows[:-1] + rows[:1]), 'observation or coverage'),
                    (dict(packet, observations=rows[:-1] + [dict(rows[-1], model='gpt-6.2-sol')]), 'roster'),
                    (dict(packet, requested_service_tier='standard'), 'metadata'),
                    (dict(packet, observations=[dict(rows[0], scored=43)] + rows[1:]), 'coverage'),
                ):
                    with self.subTest(reason=reason, packet=bad):
                        malformed = json.dumps(bad).encode()
                        f.write_bytes(malformed)
                        with patch.object(build, 'SUBSCRIPTION_FLEET_DIGEST', sha256(malformed).hexdigest()):
                            with self.assertRaisesRegex(ValueError, reason):
                                build.outputs()
                f.write_bytes(raw + b' ')
                with patch.object(build, 'SUBSCRIPTION_FLEET_DIGEST', sha256(raw).hexdigest()):
                    with self.assertRaisesRegex(ValueError, 'bytes drift'):
                        build.outputs()
                    f.unlink()
                    with self.assertRaisesRegex(ValueError, 'packet missing'):
                        build.outputs()
                f.write_bytes(raw)
                with patch.object(build, 'SUBSCRIPTION_FLEET_DIGEST', None):
                    with self.assertRaisesRegex(ValueError, 'approved byte pin'):
                        build.outputs()
                f.unlink()
                with patch.object(build, 'SUBSCRIPTION_FLEET_DIGEST', None):
                    download = root / 'site' / FILE
                    for dangling in (False, True):
                        with self.subTest(dangling=dangling):
                            if dangling:
                                download.symlink_to(f)
                            else:
                                self.assertEqual(download.read_bytes(), raw)
                            with patch('sys.argv', ['build.py', '--check']):
                                with self.assertRaisesRegex(SystemExit, 'Generated site differs'):
                                    build.main()
                            with patch('sys.argv', ['build.py']):
                                with self.assertRaisesRegex(SystemExit, f'Remove site/{FILE}'):
                                    build.main()
                            download.unlink()
                            with patch('sys.argv', ['build.py']):
                                build.main()
                    with patch('sys.argv', ['build.py', '--check']):
                        build.main()
                    self.assertEqual({p.name: p.read_bytes() for p in (root / 'site').iterdir()}, baseline)
