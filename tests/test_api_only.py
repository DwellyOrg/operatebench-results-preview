"""Current publication contains API observations only, for every provider."""
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import build


class APIOnlyTests(unittest.TestCase):
    def test_source_and_generated_publication_are_api_only(self):
        files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        self.assertEqual(len(report['models']), 38)
        self.assertFalse(any(row.get('access_mode') == 'subscription' for row in report['models']))
        pattern = re.compile(rb'subscription|\bsubs\b|openai-codex|codex-json-envelope', re.I)
        for directory in ('source', 'site'):
            for path in (build.ROOT / directory).rglob('*'):
                if path.is_file():
                    with self.subTest(path=path.relative_to(build.ROOT)):
                        self.assertIsNone(pattern.search(path.name.encode()))
                        self.assertIsNone(pattern.search(path.read_bytes()))
        for name, raw in files.items():
            with self.subTest(output=name):
                self.assertIsNone(pattern.search(name.encode()))
                self.assertIsNone(pattern.search(raw))
        for name in ('README.md', 'NOTICE'):
            self.assertIsNone(pattern.search((build.ROOT / name).read_bytes()), name)

    def test_removed_downloads_require_explicit_cleanup_before_any_write(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('source', 'tools'):
                shutil.copytree(build.ROOT / name, root / name)
            shutil.copyfile(build.ROOT / 'LICENSE-DATA', root / 'LICENSE-DATA')
            site = root / 'site'

            def run_build(*args):
                with patch('sys.argv', ['build.py', *args]):
                    build.main()

            def site_bytes():
                return {str(p.relative_to(site)): p.read_bytes()
                        for p in site.rglob('*') if p.is_file()}

            with patch.object(build, 'ROOT', root):
                run_build()
                expected = site_bytes()
                for name in ('OPENAI_SUBSCRIPTIONS.json', 'OPENAI_SUBSCRIPTIONS_SAME44_FLEET.json',
                             'removed-provider-results.json', 'obsolete/results.json'):
                    for dangling in (False, True):
                        with self.subTest(download=name, dangling=dangling):
                            download = site / name
                            download.parent.mkdir(parents=True, exist_ok=True)
                            if dangling:
                                download.symlink_to(root / 'missing-packet')
                            else:
                                download.write_bytes(b'{"obsolete": true}\n')
                            before = site_bytes()
                            for args, message in ((('--check',), 'Generated site differs'),
                                                  ((), 'Remove unexpected generated files')):
                                with self.assertRaisesRegex(SystemExit, message):
                                    run_build(*args)
                                self.assertEqual(site_bytes(), before)
                                self.assertTrue(download.exists() or download.is_symlink())
                            download.unlink()
                            run_build()
                            run_build('--check')
                            self.assertEqual(site_bytes(), expected)


if __name__ == '__main__':
    unittest.main()
