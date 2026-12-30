# Timeline Video

A Codex skill that turns an Android Google Maps Timeline export into a vertical travel film. Routes accumulate over time as the camera follows each trip. City close-ups include a miniature overview, visit counts and local distance.

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). For phone imports, also install [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools).

1. [Export Timeline on Android](https://support.google.com/maps/answer/6258979?co=GENIE.Platform%3DAndroid&hl=en) and save `Timeline.json` in Downloads.
2. Enable USB debugging and authorize your computer, or copy the file to your computer yourself.
3. Run one command from this repository. Omit the year to use the newest available year.

```sh
uv run --python 3.12 scripts/make.py --adb --year 2026
uv run --python 3.12 scripts/make.py --input "/path/to/Timeline.json" --year 2026
```

To use it in Codex, copy this repository into `~/.codex/skills/travel-timeline-video` and start a new session. Ask `$travel-timeline-video Make my travel video for 2026 from my Android phone.`

Use `--inspect` to check the itinerary without fetching satellite imagery. Use `--preview` for a contact sheet. See [SKILL.md](SKILL.md) for customization and troubleshooting.

## Privacy and accuracy

The JSON stays local. Satellite tile requests reveal approximate map areas to Esri. Generated videos and previews may show home or work locations. Keep personal exports, caches and renders out of Git.

City names are estimated offline using [GeoNames](https://www.geonames.org/). Flight arcs are illustrative and gaps in recorded routes may be connected visually.
