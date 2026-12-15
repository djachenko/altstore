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
        self.config = read_json(ROOT / "config.json")
        self.app = {
            "name": "Example",
            "subtitle": "Subtitle",
            "localizedDescription": "Description",
            "developerName": "Developer",
            "iconURL": "https://example.com/icon.png",
        }
        self.metadata = {
            "bundleIdentifier": "example.app",
            "buildVersion": "42",
            "minOSVersion": "18.0",
            "appPermissions": {
                "entitlements": [],
                "privacy": {},
            },
        }
        self.release = {
            "tag_name": "v1.2.0",
            "draft": False,
            "prerelease": False,
            "published_at": "2025-01-02T03:04:05Z",
            "body": "Notes",
            "assets": [
                {
                    "name": "App.ipa",
                    "state": "uploaded",
                    "size": 100,
                    "browser_download_url": "https://github.com/example/app/releases/download/v1.2.0/App.ipa",
                },
                {
                    "name": "altstore.json",
                    "state": "uploaded",
                    "browser_download_url": "https://github.com/example/app/releases/download/v1.2.0/altstore.json",
                },
            ],
        }

    def import_release(
        self,
        path,
        repo="djachenko/example",
        release=None,
        app=None,
        metadata=None,
        owner="djachenko",
        private=False,
        tag="v1.2.0",
    ):
        release = self.release if release is None else release
        app = self.app if app is None else app
        metadata = self.metadata if metadata is None else metadata

        with patch(
            "sync_feed.fetch_api",
            side_effect=[
                {
                    "owner": {
                        "login": owner,
                    },
                    "private": private,
                },
                app,
            ],
        ), patch("sync_feed.fetch_release", return_value=release) as fetch, patch(
            "sync_feed.fetch_metadata", return_value=metadata
        ):
            sync(self.config, path, repo, tag)

        fetch.assert_called_once_with(repo, tag)

    def test_exact_release_import_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.json"
            self.import_release(path)
            before = path.read_bytes()

            self.import_release(path)

            self.assertEqual(before, path.read_bytes())
            version = read_json(path)["apps"][0]["versions"][0]
            self.assertEqual(
                (
                    version["version"],
                    version["buildVersion"],
                    version["size"],
                ),
                (
                    "1.2.0",
                    "42",
                    100,
                ),
            )
            self.assertEqual(
                version["downloadURL"],
                self.release["assets"][0]["browser_download_url"],
            )

    def test_multiple_apps_and_repeat_are_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.json"
            self.import_release(
                path, metadata=dict(self.metadata, bundleIdentifier="z.example.app")
            )
            self.import_release(
                path, metadata=dict(self.metadata, bundleIdentifier="a.example.app")
            )
            before = path.read_bytes()

            self.import_release(
                path, metadata=dict(self.metadata, bundleIdentifier="a.example.app")
            )

            self.assertEqual(before, path.read_bytes())
            self.assertEqual(
                [app["bundleIdentifier"] for app in read_json(path)["apps"]],
                [
                    "a.example.app",
                    "z.example.app",
                ],
            )

    def test_replacement_from_another_repo_preserves_history_and_updates_fields(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.json"
            self.import_release(
                path,
                repo="djachenko/old",
                release=dict(self.release, tag_name="v1.1.0"),
                tag="v1.1.0",
            )
            self.import_release(path, repo="djachenko/old")
            changed = copy.deepcopy(self.release)
            changed["assets"][0][
                "browser_download_url"
            ] = "https://github.com/djachenko/new/releases/download/v1.2.0/new.ipa"
            changed["assets"][0]["size"] = 999

            self.import_release(
                path,
                repo="djachenko/new",
                release=changed,
                app=dict(self.app, name="New name"),
            )

            listing = read_json(path)["apps"][0]
            self.assertEqual(listing["name"], "New name")
            self.assertEqual(
                [v["version"] for v in listing["versions"]],
                [
                    "1.2.0",
                    "1.1.0",
                ],
            )
            self.assertEqual(listing["versions"][0]["size"], 999)
            self.assertEqual(
                listing["versions"][0]["downloadURL"],
                changed["assets"][0]["browser_download_url"],
            )

    def test_rejected_inputs_do_not_change_files(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.json"
            path.write_text("unchanged")
            cards = Path(d) / "apps"
            cards.mkdir()
            (cards / "sentinel").write_text("unchanged")
            cases = [
                {
                    "owner": "other",
                },
                {
                    "private": True,
                },
                {
                    "metadata": dict(self.metadata, bundleIdentifier="../bad"),
                },
                {
                    "release": dict(self.release, assets=self.release["assets"][1:]),
                },
                {
                    "release": dict(
                        self.release,
                        assets=self.release["assets"]
                        + [
                            self.release["assets"][0],
                        ],
                    ),
                },
                {
                    "release": dict(self.release, tag_name="v9.0.0"),
                },
                {
                    "release": dict(self.release, draft=True),
                },
                {
                    "app": dict(self.app, iconURL="invalid"),
                },
            ]

            for case in cases:
                with self.subTest(case=case):
                    with self.assertRaises(ValueError):
                        self.import_release(path, **case)

                    self.assertEqual(path.read_text(), "unchanged")
                    self.assertEqual(
                        {p.name: p.read_text() for p in cards.iterdir()},
                        {
                            "sentinel": "unchanged",
                        },
                    )

    def test_older_release_preserves_latest_permissions(self):
        first = generate(
            self.config, self.app, self.metadata, dict(self.release, tag_name="2.0.0")
        )
        before = copy.deepcopy(first)
        old_metadata = dict(
            self.metadata,
            appPermissions={
                "entitlements": [
                    "example",
                ],
                "privacy": {},
            },
        )

        result = generate(self.config, self.app, old_metadata, self.release, first)

        self.assertEqual(first, before)
        self.assertEqual(
            [v["version"] for v in result["apps"][0]["versions"]],
            [
                "2.0.0",
                "1.2.0",
            ],
        )
        self.assertEqual(
            result["apps"][0]["appPermissions"], self.metadata["appPermissions"]
        )


if __name__ == "__main__":
    unittest.main()
