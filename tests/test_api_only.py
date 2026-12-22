"""Current publication contains API observations only, for every provider."""
import json
import os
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
        self.assertEqual(len(report['models']), 38 + int(build.ASTRA63_DIGEST is not None) + len(build.load_december()))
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

    def test_nonregular_expected_outputs_are_rejected_before_any_output_io(self):
        files = build.outputs()
        name = list(files)[-1]  # A late entry must be checked before earlier output I/O.
        for kind in ('directory-symlink', 'dangling-symlink', 'file-symlink', 'directory', 'fifo'):
            for args in (('--check',), ()):
                with self.subTest(kind=kind, args=args), TemporaryDirectory() as directory:
                    root = Path(directory)
                    site = root / 'site'
                    site.mkdir()
                    for output, raw in files.items():
                        (site / output).write_bytes(raw)
                    external = root / 'external-file'
                    external.write_bytes(b'External target must not change.\n')
                    external_before = external.read_bytes()
                    external_directory = root / 'external-directory'
                    external_directory.mkdir()
                    missing = root / 'missing-target'
                    entry = site / name
                    entry.unlink()
                    if kind == 'directory-symlink':
                        entry.symlink_to(external_directory, target_is_directory=True)
                    elif kind == 'dangling-symlink':
                        entry.symlink_to(missing)
                    elif kind == 'file-symlink':
                        entry.symlink_to(external)
                    elif kind == 'directory':
                        entry.mkdir()
                    else:
                        os.mkfifo(entry)
                    before = entry.lstat()
                    with patch.object(build, 'ROOT', root), \
                         patch.object(build, 'outputs', return_value=files), \
                         patch('sys.argv', ['build.py', *args]), \
                         patch.object(Path, 'read_bytes', side_effect=AssertionError('Output read before refusal')), \
                         patch.object(Path, 'write_bytes', side_effect=AssertionError('Output write before refusal')):
                        with self.assertRaisesRegex(SystemExit, 'Remove non-regular generated entries before rebuilding: ' + re.escape(name)):
                            build.main()
                    self.assertEqual(entry.lstat(), before)
                    self.assertEqual(external.read_bytes(), external_before)
                    self.assertEqual(list(external_directory.iterdir()), [])
                    self.assertFalse(missing.exists())
                    for output, raw in files.items():
                        if output != name:
                            self.assertEqual((site / output).read_bytes(), raw)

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
