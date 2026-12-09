"""Update the catalog from a tagged release or the latest stable releases."""

import argparse
import json
import plistlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from altstore_source import generate, published_version, read_json, version_number, write_json


def fetch_release(repo, ref):
    result = subprocess.run(
        [
            "curl", "--silent", "--show-error", "--max-time", "60",
            "--write-out", "\n%{http_code}", "--header", "Accept: application/vnd.github+json",
            f"https://api.github.com/repos/{repo}/releases/{ref}",
        ],
        capture_output=True, text=True, check=True,
    )
    body, _, status = result.stdout.rpartition("\n")
    if status == "404":
        return None
    if status != "200":
        message = json.loads(body).get("message", "GitHub API request failed")
        raise RuntimeError(f"GitHub API {status}: {message}")
    return json.loads(body)


def latest_release(repo):
    return fetch_release(repo, "latest")


def download_ipa(url, path):
    subprocess.run(
        [
            "curl", "--fail", "--silent", "--show-error", "--location",
            "--proto", "=https", "--proto-redir", "=https", "--max-time", "180",
            "--output", str(path), url,
        ],
        check=True,
    )


def sync(config, source_path, target=None):
    apps = config["apps"]
    tag = None
    if target is not None:
        repository, tag = target
        version_number(tag)
        apps = [app for app in apps if app["repo"] == repository]
        if not apps:
            raise ValueError(f"Repository is not in the catalog: {repository}")

    source = read_json(source_path) if source_path.exists() else {"apps": [], "news": []}
    source = {**config["source"], "apps": source["apps"], "news": source["news"]}
    errors = 0

    for app in apps:
        repo = app["repo"]
        try:
            release = fetch_release(repo, f"tags/{tag}") if tag else latest_release(repo)
            if release is None:
                if tag:
                    raise ValueError(f"Release {tag} is not published")
                print(f"{repo}: no published release yet")
                continue
            if tag and release["tag_name"] != tag:
                raise ValueError(f"Expected release {tag}, got {release['tag_name']}")

            version = published_version(release)
            assets = [
                asset for asset in release["assets"]
                if asset["name"] == app["ipaName"] and asset["state"] == "uploaded"
            ]
            if not assets:
                if tag:
                    raise ValueError(f"Release {tag} has no uploaded {app['ipaName']}")
                print(f"{repo}: {release['tag_name']} has no {app['ipaName']} yet")
                continue

            current = next(
                (entry for entry in source["apps"] if entry["bundleIdentifier"] == app["bundleIdentifier"]),
                None,
            )
            if current and any(entry["version"] == version for entry in current["versions"]):
                print(f"{repo}: {version} already in the source")
                continue

            with tempfile.TemporaryDirectory() as directory:
                ipa = Path(directory) / "app.ipa"
                download_ipa(assets[0]["browser_download_url"], ipa)
                source = generate(config, app, ipa, release, source)

            print(f"{repo}: added {version}")
        except (OSError, ValueError, KeyError, TypeError, RuntimeError,
                subprocess.SubprocessError, zipfile.BadZipFile, plistlib.InvalidFileException) as error:
            print(f"{repo}: {error}", file=sys.stderr)
            errors += 1

    write_json(source_path, source)
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("apps.json"))
    parser.add_argument("--source", type=Path, default=Path("source.json"))
    parser.add_argument("--release", nargs=2, metavar=("REPOSITORY", "TAG"))
    args = parser.parse_args()
    try:
        status = sync(read_json(args.config), args.source, args.release)
    except ValueError as error:
        parser.error(str(error))
    sys.exit(status)


if __name__ == "__main__":
    main()
