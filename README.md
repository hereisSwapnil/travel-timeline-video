# Travel Timeline Video

A portable skill that turns an Android or iOS Google Maps Timeline export into a vertical travel film. Routes accumulate over time as the camera follows each trip. City close-ups include a miniature overview, visit counts and local distance.

## Simple workflow

### 1. Install the skill

Download this repository as a ZIP, extract it, and add the `travel-timeline-video` folder to the skill directory used by your AI agent. Then restart or reload the agent so it discovers the skill.

If your agent supports skill names, invoke it as `travel-timeline-video`. The exact installation folder and invocation syntax depend on the agent you use.

### 2. Get your Timeline data

### Android

1. Open **Settings** → **Location** → **Location services** → **Timeline**.
2. Tap **Export Timeline data** → **Continue**, choose a folder such as **Downloads**, then tap **Save**.
3. Copy `Timeline.json` to your computer with USB, AirDrop, Google Drive or another file-transfer method. USB debugging is only needed when the agent supports automatic Android ADB import.

### iPhone or iPad

1. Open **Google Maps** → profile picture → **Settings** → **Location & Privacy**.
2. Tap **Export Timeline data**. If needed, look under **Personal content** → **Location settings**.
3. Choose **Save to Files**, select iCloud Drive or **On My iPhone**, and tap **Save**. Google usually names the file `location-history.json`.
4. Copy the JSON to the computer with AirDrop, iCloud Drive or USB.

### 3. Give the file to the agent

Attach `Timeline.json` from Android or `location-history.json` from iPhone/iPad to your agent, then say:

> Use `travel-timeline-video` to make my travel video for 2026.

The agent will read the export, detect the travel year, create the cumulative route animation, zoom into major cities, and return an MP4 video. Replace `2026` with the year you want. You can also say “use the newest year” to let the skill choose automatically.

## Advanced command-line use

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). For automatic Android imports, also install [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools/). Run these commands from the repository and omit `--year` to use the newest available year.

```sh
uv run --python 3.12 scripts/make.py --adb --year 2026
uv run --python 3.12 scripts/make.py --input "/path/to/Timeline.json" --year 2026
uv run --python 3.12 scripts/make.py --input "/path/to/location-history.json" --year 2026
```

This is a portable skill package. Add the repository to the skill or tools directory used by your agent, then invoke it by its skill name, `travel-timeline-video`, using that agent's normal skill syntax. The package does not require Codex and contains no agent-specific API calls.

Use `--inspect` to check the itinerary without fetching satellite imagery. Use `--preview` for a contact sheet. See [SKILL.md](SKILL.md) for customization and troubleshooting.

## Privacy and accuracy

The JSON stays local. Satellite tile requests reveal approximate map areas to Esri. Generated videos and previews may show home or work locations. Keep personal exports, caches and renders out of Git.

City names are estimated offline using [GeoNames](https://www.geonames.org/). Flight arcs are illustrative and gaps in recorded routes may be connected visually.
