# AltStore source

This repository publishes an AltStore Classic and SideStore source for iPhone apps distributed through public GitHub Releases.

- Configure apps and source metadata in `apps.json`. Keep the source identifier stable after publication.
- Treat `source.json` as generated. The sync workflow updates it on `master` and publishes it alongside the static `docs/index.html` on GitHub Pages.
- Run `python3 -B -m unittest discover -s scripts/tests` after changing the generator or the workflow.
