---
name: travel-timeline-video
description: Make a vertical travel video from a Google Maps Timeline Android JSON export, either pulled over authorized ADB or supplied as a local file. Use for year-in-review travel maps with cumulative routes, satellite city zooms and flight animation.
---

# Timeline Video

Use the bundled renderer as-is for the standard edit. Run from the user's output folder. Set SKILL to this skill's absolute directory. Keep personal files outside the skill.

## Get the export

If the user has supplied a file, use it directly. Otherwise, for an authorized Android import, have the owner complete these phone steps if needed.

1. In Android Settings open Location → Location services → Timeline → Export Timeline data. Continue and save **Timeline.json** in Downloads. Wait for completion.
2. Enable USB debugging under Developer options. Connect with a data cable, unlock the phone, and approve debugging only for the intended computer. The user can turn debugging off after import.

ADB copies one exported file. Never access private app storage, scan unrelated files, root the device or delete the phone copy. Use the requested device. For multiple phones run `adb devices` and use `--serial SERIAL` for the selected one. If uncertain, ask which phone. Use `--remote "/sdcard/Download/Timeline (1).json"` for a renamed export. Documents is also supported.

## Make the video

Check for [uv](https://docs.astral.sh/uv/getting-started/installation/) and, for phone import, [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools). The script declares its Python dependencies and includes an FFmpeg fallback. Use the requested year or omit the flag for the newest year in the export. Use one command.

```sh
uv run --python 3.12 "$SKILL/scripts/make.py" --adb --year 2026
uv run --python 3.12 "$SKILL/scripts/make.py" --input "/path/to/Timeline.json" --year 2026
```

The export stays local. Explain before rendering that Esri receives satellite tile requests revealing approximate map areas. City names come from offline GeoNames data. The default temporary folder holds the pulled JSON, job and imagery until the command exits. The original phone or local file is unchanged. Do not publish or share the movie without authorization.

- Use `--inspect` to check years, approximate itinerary and totals without imagery requests. Avoid pasting private route logs into chat.
- Use `--preview` to make a JPEG contact sheet instead of the MP4. A full run needs neither preliminary step. For repeat renders an optional private `--cache DIR` retains map tiles. Use `--offline --cache DIR` for a movie with already cached tiles. Python packages must also be available.
- Use `--output FILE` for a unique destination. Existing files are protected. Use `--title` or `--timezone Europe/Paris` for overrides. For custom edits copy [style.json](assets/style.json) to the project and pass `--style FILE`. The city_names object maps a detected name to its preferred label.
- Expect Android semanticSegments with timestamped activities. Export again if there are no mapped activities. The script compresses idle time, approximates city clusters and joins sparse GPS points. Flight curves are illustrative. Report any inferred endpoint printed by the tool.

## Deliver

Return the saved Journey_YEAR.mp4 with a clickable absolute path. Verify playback and sample a close-up, a transition if present and the closing map. Default output is silent H.264, 1080×1920 at 30 fps. Earlier routes should remain on wide shots and the overview inset. Return visits add to local totals. Remind the owner that frequent locations may be visible before public sharing.

[Google export instructions](https://support.google.com/maps/answer/6258979?co=GENIE.Platform%3DAndroid&hl=en) · [ADB setup](https://developer.android.com/tools/adb) · [GeoNames attribution](https://www.geonames.org/)
