"""Update the source from one exact published GitHub Release."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from altstore_source import generate, read_json, version_number, write_json


def fetch_release(repo, tag):
    url = f"https://api.github.com/repos/{repo}/releases/tags/{quote(tag, safe='')}"
    result = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--max-time", "60", url],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def fetch_metadata(url):
    if not url.startswith("https://github.com/"):
        raise ValueError("Expected an HTTPS GitHub release asset")
    with urlopen(url, timeout=60) as response:
        return json.load(response)


def sync(config, source_path, repository, tag):
    version_number(tag)
    matches = [app for app in config["apps"] if app["repo"] == repository]
    if len(matches) != 1:
        raise ValueError("Repository must match exactly one configured app")
    release = fetch_release(repository, tag)
    if release["tag_name"] != tag:
        raise ValueError("Release tag does not match dispatch")
    assets = [a for a in release["assets"] if a["name"] == "altstore.json" and a["state"] == "uploaded"]
    if len(assets) != 1:
        raise ValueError("Expected one uploaded altstore.json")
    metadata = fetch_metadata(assets[0]["browser_download_url"])
    previous = read_json(source_path) if source_path.exists() else {"apps": [], "news": []}
    result = generate(config, matches[0], metadata, release, previous)
    write_json(source_path, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("tag")
    parser.add_argument("--config", type=Path, default=Path("apps.json"))
    parser.add_argument("--source", type=Path, default=Path("source.json"))
    args = parser.parse_args()
    try:
        sync(read_json(args.config), args.source, args.repository, args.tag)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
