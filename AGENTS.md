# AltStore source

This repository publishes an AltStore Classic and SideStore source for iPhone apps distributed through public GitHub Releases.

- Configure apps and source metadata in `apps.json`. Keep the source identifier stable after publication.
- Treat `source.json` and `docs/index.html` as generated files. The sync workflow updates them on `master`.
- Run `python3 -B -m unittest discover -s scripts/tests` after changing the generator or the workflow.
