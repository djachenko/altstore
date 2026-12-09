"""Render the static installation page from the catalog and available versions."""

import argparse
from html import escape
from pathlib import Path
from urllib.parse import quote

from altstore_source import read_json


def render(config, source):
    source_url = config["source"]["sourceURL"]
    source_name = escape(config["source"]["name"])
    encoded_url = quote(source_url, safe="")
    versions = {
        app["bundleIdentifier"]: app["versions"][0]["version"]
        for app in source["apps"] if app["versions"]
    }
    apps = []
    for app in config["apps"]:
        name = escape(app["name"])
        subtitle = escape(app["subtitle"])
        repo = escape(app["repo"])
        version = versions.get(app["bundleIdentifier"])
        status = f"Версия {escape(version)}" if version else "Ожидает первой сборки"
        apps.append(
            f'<li><h2><a href="https://github.com/{repo}">{name}</a></h2>'
            f'<p>{subtitle}</p><small>{status}</small></li>'
        )

    if versions:
        actions = f"""
    <nav aria-label="Добавить источник">
      <a class="button" href="altstore-classic://source?url={encoded_url}">Открыть в AltStore Classic</a>
      <a class="button" href="sidestore://source?url={encoded_url}">Открыть в SideStore</a>
    </nav>
    <p>Для добавления вручную скопируйте адрес источника.</p>
    <a class="source" href="{escape(source_url)}">{escape(source_url)}</a>"""
    else:
        actions = "    <p>Ссылки на установку появятся после первой публикации IPA.</p>"

    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>{source_name}</title>
  <style>
    :root {{ font-family: system-ui, sans-serif; line-height: 1.55; }}
    body {{ margin: 0; }}
    main {{ max-width: 42rem; margin: 0 auto; padding: 3rem 1.25rem 4rem; }}
    h1 {{ font-size: clamp(2rem, 6vw, 3rem); line-height: 1.2; }}
    h2, p {{ margin: 0 0 .45rem; }}
    a {{ color: inherit; }}
    nav {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.25rem 0; }}
    .button {{ border: 1px solid currentColor; border-radius: .6rem; padding: .55rem .85rem; text-decoration: none; }}
    .button:hover {{ text-decoration: underline; }}
    .source {{ overflow-wrap: anywhere; }}
    ul {{ list-style: none; padding: 0; margin-top: 2rem; }}
    li {{ border-top: 1px solid color-mix(in srgb, currentColor 25%, transparent); padding: 1rem 0; }}
  </style>
</head>
<body>
  <main>
    <h1>{source_name}</h1>
{actions}
    <ul>
      {chr(10).join(apps)}
    </ul>
  </main>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("apps.json"))
    parser.add_argument("--source", type=Path, default=Path("source.json"))
    parser.add_argument("--output", type=Path, default=Path("docs/index.html"))
    args = parser.parse_args()
    args.output.write_text(render(read_json(args.config), read_json(args.source)), encoding="utf-8")


if __name__ == "__main__":
    main()
