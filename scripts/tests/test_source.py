import copy
import plistlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from altstore_source import generate, read_json
from gen_pages import render
from sync_feed import sync

ROOT = Path(__file__).resolve().parents[2]


class SourceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.config = read_json(ROOT / "apps.json")
        self.app = self.config["apps"][0]
        self.release = {
            "tag_name": "v1.2.0",
            "draft": False,
            "prerelease": False,
            "published_at": "2025-01-02T03:04:05Z",
            "body": "Test release notes",
            "assets": [],
        }

    def write_ipa(self, app=None, version="1.2.0", build="42", platform="iPhoneOS", extension=True):
        app = app or self.app
        ipa = self.directory / "fixture.ipa"
        info = {
            "CFBundleIdentifier": app["bundleIdentifier"],
            "CFBundleShortVersionString": version,
            "CFBundleVersion": build,
            "CFBundleSupportedPlatforms": [platform],
            "MinimumOSVersion": "18.0",
        }
        with zipfile.ZipFile(ipa, "w") as archive:
            archive.writestr("Payload/App.app/Info.plist", plistlib.dumps(info))
            if extension:
                for index, identifier in enumerate(app["requiredExtensions"]):
                    extension_info = {
                        **info, "CFBundleIdentifier": identifier,
                        "NSCameraUsageDescription": "Test extension privacy permission",
                    }
                    archive.writestr(
                        f"Payload/App.app/PlugIns/Widget{index}.appex/Info.plist",
                        plistlib.dumps(extension_info),
                    )
        return ipa

    def test_initial_source_preserves_metadata_and_privacy(self):
        ipa = self.write_ipa()
        source = generate(self.config, self.app, ipa, self.release)
        self.assertEqual(source["identifier"], self.config["source"]["identifier"])
        item = source["apps"][0]
        self.assertEqual(item["appPermissions"]["privacy"], {
            "NSCameraUsageDescription": "Test extension privacy permission",
        })
        self.assertEqual(item["versions"][0], {
            "version": "1.2.0", "buildVersion": "42", "date": self.release["published_at"],
            "localizedDescription": self.release["body"], "size": ipa.stat().st_size,
            "minOSVersion": "18.0",
            "downloadURL": "https://github.com/djachenko/photochem/releases/download/v1.2.0/Photochem.ipa",
        })

    def test_appends_second_app_without_mutating_previous_source(self):
        first = generate(self.config, self.app, self.write_ipa(), self.release)
        snapshot = copy.deepcopy(first)
        other = {**self.app, "bundleIdentifier": "example.second", "repo": "example/second"}
        next_source = generate(self.config, other, self.write_ipa(other), self.release, first)
        self.assertEqual(first, snapshot)
        self.assertEqual(next_source["apps"][0], first["apps"][0])
        self.assertEqual(next_source["apps"][1]["bundleIdentifier"], other["bundleIdentifier"])

    def test_older_rebuild_replaces_version_without_becoming_latest(self):
        recent = {**self.release, "tag_name": "1.10.0"}
        first = generate(self.config, self.app, self.write_ipa(version="1.10.0"), recent)
        second = generate(self.config, self.app, self.write_ipa(), self.release, first)
        third = generate(self.config, self.app, self.write_ipa(build="43"), self.release, second)
        versions = third["apps"][0]["versions"]
        self.assertEqual([entry["version"] for entry in versions], ["1.10.0", "1.2.0"])
        self.assertEqual(versions[1]["buildVersion"], "43")

    def test_rejects_nonstable_releases_and_incompatible_packages(self):
        for changes in ({"draft": True}, {"prerelease": True}, {"tag_name": "1.2.0-beta.1"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                generate(self.config, self.app, self.write_ipa(), {**self.release, **changes})
        for args in ({"version": "0.1.0"}, {"platform": "iPhoneSimulator"}, {"extension": False}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                generate(self.config, self.app, self.write_ipa(**args), self.release)

    def test_sync_keeps_successes_when_another_app_fails_and_is_idempotent(self):
        local_ipa = self.write_ipa()
        release = {
            **self.release,
            "assets": [{
                "name": self.app["ipaName"], "state": "uploaded",
                "browser_download_url": local_ipa.as_uri(),
            }],
        }
        unavailable = {**self.app, "repo": "example/unavailable", "bundleIdentifier": "example.absent"}
        config = {**self.config, "apps": [unavailable, self.app]}
        path = self.directory / "source.json"

        with (
            patch("sync_feed.latest_release", side_effect=[RuntimeError("unavailable"), release]),
            patch("sync_feed.download_ipa", side_effect=lambda url, target: shutil.copyfile(local_ipa, target)),
        ):
            self.assertEqual(sync(config, path), 1)
        self.assertEqual(read_json(path)["apps"][0]["bundleIdentifier"], self.app["bundleIdentifier"])

        before = path.read_bytes()
        with patch("sync_feed.latest_release", side_effect=[None, release]), patch("sync_feed.download_ipa") as download:
            self.assertEqual(sync(config, path), 0)
            download.assert_not_called()
        self.assertEqual(path.read_bytes(), before)

    def test_page_only_links_to_installation_when_ipa_is_available(self):
        pending = render(self.config, {"apps": []})
        self.assertIn("Photochem", pending)
        self.assertNotIn("sidestore://", pending)
        source = generate(self.config, self.app, self.write_ipa(), self.release)
        ready = render(self.config, source)
        self.assertIn("altstore-classic://source?url=https%3A%2F%2F", ready)
        self.assertIn("sidestore://source?url=https%3A%2F%2F", ready)
        self.assertIn(self.config["source"]["sourceURL"], ready)

    def test_dispatch_fetches_only_the_requested_release(self):
        ipa = self.write_ipa()
        release = {
            **self.release,
            "assets": [{
                "name": self.app["ipaName"], "state": "uploaded",
                "browser_download_url": ipa.as_uri(),
            }],
        }
        other = {**self.app, "repo": "example/other", "bundleIdentifier": "example.other"}
        config = {**self.config, "apps": [other, self.app]}
        path = self.directory / "source.json"

        with (
            patch("sync_feed.fetch_release", return_value=release) as fetch,
            patch("sync_feed.download_ipa", side_effect=lambda url, target: shutil.copyfile(ipa, target)),
        ):
            self.assertEqual(sync(config, path, (self.app["repo"], "v1.2.0")), 0)
        fetch.assert_called_once_with(self.app["repo"], "tags/v1.2.0")
        self.assertEqual([app["bundleIdentifier"] for app in read_json(path)["apps"]], [self.app["bundleIdentifier"]])

    def test_dispatch_cannot_import_missing_release_or_another_tag(self):
        path = self.directory / "source.json"
        target = (self.app["repo"], "v1.2.0")
        for release in (None, self.release, {**self.release, "tag_name": "v9.0.0"}):
            with (
                self.subTest(release=release),
                patch("sync_feed.fetch_release", return_value=release),
                patch("sync_feed.download_ipa") as download,
            ):
                self.assertEqual(sync(self.config, path, target), 1)
                download.assert_not_called()
        self.assertEqual(read_json(path)["apps"], [])


if __name__ == "__main__":
    unittest.main()
