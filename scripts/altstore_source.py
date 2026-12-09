"""Add one verified iPhone release to an AltStore source."""

import argparse
import json
import plistlib
import re
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

RELEASE_TAG = re.compile(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
APP_FIELDS = (
    "name", "bundleIdentifier", "developerName", "subtitle", "localizedDescription", "iconURL",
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
        mode="w", encoding="utf-8", dir=path.parent, delete=False,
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


def ipa_metadata(ipa, app, version):
    with zipfile.ZipFile(ipa) as archive:
        app_paths = {
            match.group()
            for name in archive.namelist()
            if (match := re.match(r"Payload/[^/]+\.app(?=/|$)", name))
        }
        if len(app_paths) != 1:
            raise ValueError("Expected exactly one app in the IPA")

        app_path = app_paths.pop()
        info = plistlib.loads(archive.read(f"{app_path}/Info.plist"))
        extensions = [
            plistlib.loads(archive.read(name))
            for name in archive.namelist()
            if re.fullmatch(rf"{re.escape(app_path)}/PlugIns/[^/]+\.appex/Info\.plist", name)
        ]

    if info["CFBundleIdentifier"] != app["bundleIdentifier"]:
        raise ValueError("IPA bundle identifier does not match the catalog")
    identifiers = {extension["CFBundleIdentifier"] for extension in extensions}
    if missing := set(app.get("requiredExtensions", [])) - identifiers:
        raise ValueError(f"Missing extensions: {', '.join(sorted(missing))}")

    privacy = {}
    for bundle in [info, *extensions]:
        if bundle["CFBundleShortVersionString"] != version:
            raise ValueError("Release tag does not match the IPA version")
        if bundle["CFBundleSupportedPlatforms"] != ["iPhoneOS"]:
            raise ValueError("Expected an iPhoneOS build")
        for key, value in bundle.items():
            if key.startswith("NS") and "UsageDescription" in key:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"Invalid privacy description: {key}")
                if key in privacy and privacy[key] != value:
                    raise ValueError(f"Conflicting privacy descriptions: {key}")
                privacy[key] = value

    return info, privacy


def generate(config, app, ipa, release, previous=None):
    version = published_version(release)
    info, privacy = ipa_metadata(ipa, app, version)
    tag = quote(release["tag_name"], safe="")
    filename = quote(app["ipaName"], safe="")
    entry = asdict(AppVersion(
        version=version,
        buildVersion=str(info["CFBundleVersion"]),
        date=release["published_at"],
        localizedDescription=release.get("body") or "",
        downloadURL=f"https://github.com/{app['repo']}/releases/download/{tag}/{filename}",
        size=ipa.stat().st_size,
        minOSVersion=info["MinimumOSVersion"],
    ))

    apps = list(previous["apps"]) if previous else []
    index = next(
        (i for i, item in enumerate(apps) if item["bundleIdentifier"] == app["bundleIdentifier"]),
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
    listing["appPermissions"] = {
        "entitlements": app.get("entitlements", []),
        "privacy": privacy,
    }
    apps[index:index + 1] = [listing]
    return {**config["source"], "apps": apps, "news": previous.get("news", []) if previous else []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("apps.json"))
    parser.add_argument("--app", required=True, help="App bundle identifier")
    parser.add_argument("--ipa", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = read_json(args.config)
    app = next((app for app in config["apps"] if app["bundleIdentifier"] == args.app), None)
    if app is None:
        parser.error(f"Unknown app: {args.app}")
    previous = read_json(args.previous) if args.previous and args.previous.exists() else None
    write_json(args.output, generate(config, app, args.ipa, read_json(args.release), previous))


if __name__ == "__main__":
    main()
