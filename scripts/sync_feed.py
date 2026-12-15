"""Update the source from one exact published GitHub Release."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from altstore_source import generate, read_json, version_number, write_json


def fetch_api(path, raw=False):
    command = "gh api --hostname github.com".split()
    command.append(path)

    if raw:
        command += [
            "-H",
            "Accept: application/vnd.github.raw+json",
        ]

    result = subprocess.run(
        command, stdout=subprocess.PIPE, text=True, check=True, timeout=60
    )

    return json.loads(result.stdout)


def fetch_release(repo, tag):
    return fetch_api(f"repos/{repo}/releases/tags/{quote(tag, safe='')}")


def fetch_metadata(url):
    if not url.startswith("https://github.com/"):
        raise ValueError("Expected an HTTPS GitHub release asset")

    with urlopen(url, timeout=60) as response:
        return json.load(response)


def sync(config, source_path, repository, tag):
    version_number(tag)

    if not re.fullmatch(
        r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repository
    ) or repository.split("/")[1] in (
        ".",
        "..",
    ):
        raise ValueError("Invalid repository")

    repo = fetch_api(f"repos/{repository}")

    if repo["owner"]["login"].lower() != "djachenko":
        raise ValueError("Untrusted repository owner")

    if repo["private"]:
        raise ValueError("Expected a public repository")

    app = fetch_api(f"repos/{repository}/contents/altstore.json", raw=True)
    release = fetch_release(repository, tag)

    if release["tag_name"] != tag:
        raise ValueError("Release tag does not match dispatch")

    assets = [
        a
        for a in release["assets"]
        if a["name"] == "altstore.json" and a["state"] == "uploaded"
    ]

    if len(assets) != 1:
        raise ValueError("Expected one uploaded altstore.json")

    metadata = fetch_metadata(assets[0]["browser_download_url"])

    cards = source_path.parent / "apps"
    previous_apps = []

    for path in sorted(cards.glob("*.json")):
        listing = read_json(path)

        if path.name != listing["bundleIdentifier"] + ".json":
            raise ValueError("Card filename does not match bundle identifier")

        previous_apps.append(listing)

    result = generate(
        config,
        app,
        metadata,
        release,
        {
            "apps": previous_apps,
            "news": config.get("news", []),
        },
    )
    result["apps"].sort(key=lambda item: item["bundleIdentifier"])

    cards.mkdir(exist_ok=True)
    bundle = metadata["bundleIdentifier"]
    listing = next(
        item for item in result["apps"] if item["bundleIdentifier"] == bundle
    )
    write_json(cards / f"{bundle}.json", listing)
    write_json(source_path, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("tag")
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("--source", type=Path, default=Path("source.json"))
    args = parser.parse_args()

    try:
        sync(read_json(args.config), args.source, args.repository, args.tag)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ) as error:
        print(error, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
