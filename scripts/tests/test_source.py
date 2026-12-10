import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from altstore_source import generate, read_json
from sync_feed import sync

ROOT = Path(__file__).resolve().parents[2]


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.config = read_json(ROOT / 'apps.json')
        self.app = self.config['apps'][0]
        self.metadata = {'bundleIdentifier': self.app['bundleIdentifier'], 'buildVersion': '42',
                         'minOSVersion': '18.0', 'appPermissions': {'entitlements': [], 'privacy': {}}}
        self.release = {'tag_name': 'v1.2.0', 'draft': False, 'prerelease': False,
                        'published_at': '2025-01-02T03:04:05Z', 'body': 'Notes', 'assets': [
                            {'name': self.app['ipaName'], 'state': 'uploaded', 'size': 100,
                             'browser_download_url': 'https://github.com/example/app/releases/download/v1.2.0/App.ipa'},
                            {'name': 'altstore.json', 'state': 'uploaded',
                             'browser_download_url': 'https://github.com/example/app/releases/download/v1.2.0/altstore.json'}]}

    def test_exact_release_import_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.json'
            with patch('sync_feed.fetch_release', return_value=self.release) as fetch, patch('sync_feed.fetch_metadata', return_value=self.metadata):
                sync(self.config, path, self.app['repo'], 'v1.2.0')
                before = path.read_bytes()
                sync(self.config, path, self.app['repo'], 'v1.2.0')
            fetch.assert_called_with(self.app['repo'], 'v1.2.0')
            self.assertEqual(before, path.read_bytes())
            version = read_json(path)['apps'][0]['versions'][0]
            self.assertEqual((version['version'], version['buildVersion'], version['size']), ('1.2.0', '42', 100))
            self.assertEqual(version['downloadURL'], self.release['assets'][0]['browser_download_url'])

    def test_failures_do_not_touch_catalog(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.json'
            path.write_text('{"apps": [], "news": []}')
            before = path.read_bytes()
            for release, metadata in [(dict(self.release, tag_name='v9.0.0'), self.metadata),
                                      (dict(self.release, draft=True), self.metadata),
                                      (dict(self.release, assets=[]), self.metadata),
                                      (self.release, dict(self.metadata, bundleIdentifier='wrong'))]:
                with self.subTest(release=release), patch('sync_feed.fetch_release', return_value=release), patch('sync_feed.fetch_metadata', return_value=metadata):
                    with self.assertRaises((ValueError, KeyError)):
                        sync(self.config, path, self.app['repo'], 'v1.2.0')
                self.assertEqual(path.read_bytes(), before)

    def test_older_release_preserves_latest_permissions(self):
        first = generate(self.config, self.app, self.metadata, dict(self.release, tag_name='2.0.0'))
        before = copy.deepcopy(first)
        old_metadata = dict(self.metadata, appPermissions={'entitlements': ['example'], 'privacy': {}})
        result = generate(self.config, self.app, old_metadata, self.release, first)
        self.assertEqual(first, before)
        self.assertEqual([v['version'] for v in result['apps'][0]['versions']], ['2.0.0', '1.2.0'])
        self.assertEqual(result['apps'][0]['appPermissions'], self.metadata['appPermissions'])


if __name__ == '__main__':
    unittest.main()
