"""Add one verified iPhone release to an AltStore source."""

import json
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

RELEASE_TAG = re.compile(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
APP_FIELDS = (
    "name",
    "bundleIdentifier",
    "developerName",
    "subtitle",
    "localizedDescription",
    "iconURL",
)


@dataclass(frozen=True)
class AppVersion:
    version: str
    buildVersion: str
    date: str
    localizedDescription: str
    downloadURL: str
    size: int
    minOSVersion: str


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    if path.exists() and path.read_text(encoding="utf-8") == text:
        return

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        delete=False,
    ) as file:
        temporary = Path(file.name)

        try:
            file.write(text)
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def version_number(tag):
    match = RELEASE_TAG.fullmatch(tag)

    if not match:
        raise ValueError(f"Unsupported version: {tag}")

    return tuple(map(int, match.groups()))


def published_version(release):
    if release["draft"] or release["prerelease"]:
        raise ValueError("Expected a published stable release")

    tag = release["tag_name"]
    version_number(tag)
    datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))

    return tag.removeprefix("v")


def generate(config, app, metadata, release, previous=None):
    version = published_version(release)

    if not isinstance(metadata["bundleIdentifier"], str) or not re.fullmatch(
        r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", metadata["bundleIdentifier"]
    ):
        raise ValueError("Invalid bundle identifier")

    app = {
        **app,
        "bundleIdentifier": metadata["bundleIdentifier"],
    }

    if not all(isinstance(app.get(k), str) and app[k].strip() for k in APP_FIELDS):
        raise ValueError("Invalid app metadata")

    icon = urlparse(app["iconURL"])

    if icon.scheme != "https" or not icon.netloc:
        raise ValueError("Invalid icon URL")

    if "tintColor" in app and (
        not isinstance(app["tintColor"], str)
        or not re.fullmatch(r"#[0-9a-fA-F]{6}", app["tintColor"])
    ):
        raise ValueError("Invalid tintColor")

    assets = [
        asset
        for asset in release["assets"]
        if asset["name"].lower().endswith(".ipa") and asset["state"] == "uploaded"
    ]

    if (
        len(assets) != 1
        or not isinstance(assets[0]["size"], int)
        or assets[0]["size"] <= 0
    ):
        raise ValueError("Expected one non-empty IPA asset")

    if not all(
        isinstance(metadata[key], str) and metadata[key]
        for key in (
            "buildVersion",
            "minOSVersion",
        )
    ):
        raise ValueError("Invalid build or minimum iOS version")

    permissions = metadata["appPermissions"]

    if not isinstance(permissions["entitlements"], list) or \
            not all(isinstance(item, str) and item for item in permissions["entitlements"]):
        raise ValueError("Invalid entitlements")

    if not isinstance(permissions["privacy"], dict) or not all(
        isinstance(k, str) and isinstance(v, str) and v.strip()
        for k, v in permissions["privacy"].items()
    ):
        raise ValueError("Invalid privacy permissions")

    entry = asdict(
        AppVersion(
            version=version,
            buildVersion=metadata["buildVersion"],
            date=release["published_at"],
            localizedDescription=release.get("body") or "",
            downloadURL=assets[0]["browser_download_url"],
            size=assets[0]["size"],
            minOSVersion=metadata["minOSVersion"],
        )
    )

    apps = list(previous["apps"]) if previous else []
    index = next(
        (
            i
            for i, item in enumerate(apps)
            if item["bundleIdentifier"] == app["bundleIdentifier"]
        ),
        len(apps),
    )

    versions = apps[index]["versions"] if index < len(apps) else []
    versions = [item for item in versions if item["version"] != version]
    versions.append(entry)
    versions.sort(key=lambda item: version_number(item["version"]), reverse=True)

    listing = {field: app[field] for field in APP_FIELDS}

    if "tintColor" in app:
        listing["tintColor"] = app["tintColor"]

    listing["versions"] = versions
    listing["appPermissions"] = (
        permissions
        if versions[0]["version"] == version or index == len(apps)
        else apps[index]["appPermissions"]
    )

    apps[index : index + 1] = [
        listing,
    ]

    return {
        **config["source"],
        "apps": apps,
        "news": previous.get("news", []) if previous else [],
    }
