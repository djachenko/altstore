# AltStore source

This repository publishes an AltStore Classic and SideStore source for iPhone apps distributed through public GitHub Releases.

- Configure source metadata in `config.json`. Keep the source identifier stable after publication.
- Store one listing per bundle ID in `apps/`. Import app descriptions from the producer's default branch and build metadata from its release as described in README.md.
- Treat `source.json` as generated. The sync workflow updates it on `master` and publishes it alongside the static `docs/index.html` on GitHub Pages.
- Run `python3 -B -m unittest discover -s scripts/tests` after changing the generator or the workflow.
