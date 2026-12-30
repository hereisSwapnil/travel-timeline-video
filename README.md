# Travel Timeline Video

A portable AI agent skill that turns an Android or iOS Google Maps Timeline export into a vertical travel film. Routes accumulate over time as the camera follows each trip, with satellite city close-ups showing a miniature overview, visit counts, and local distance.

## Quick start

### 1. Install the skill

**Option A — Ask your AI agent to install it (recommended)**

Copy and paste this prompt into your AI agent:

> Install the `travel-timeline-video` skill from `https://github.com/hereisSwapnil/travel-timeline-video` by cloning it into your skills directory, then reload or discover the skill.

**Option B — Install via CLI**

```sh
npx skills add hereisSwapnil/travel-timeline-video
```

Or clone directly into your agent's skills directory (for example `~/.agents/skills/` or `~/.gemini/config/skills/`):

```sh
git clone https://github.com/hereisSwapnil/travel-timeline-video.git ~/.agents/skills/travel-timeline-video
```

**Option C — Manual ZIP download**

Download this repository as a ZIP, extract it, and place the `travel-timeline-video` folder into your agent's skills directory. Restart or reload the agent to discover it.

### 2. Export your Timeline data

#### Android

1. Open **Settings** → **Location** → **Location services** → **Timeline**.
2. Tap **Export Timeline data** → **Continue**, choose a folder (such as **Downloads**), and tap **Save**.
3. Copy `Timeline.json` to your computer via USB, AirDrop, Google Drive, or another transfer method.

#### iPhone or iPad

1. Open **Google Maps** → profile picture → **Settings** → **Location & Privacy**.
2. Tap **Export Timeline data** (or look under **Personal content** → **Location settings**).
3. Choose **Save to Files**, select iCloud Drive or **On My iPhone**, and tap **Save** (usually named `location-history.json`).
4. Copy the JSON file to your computer via AirDrop, iCloud Drive, or USB.

### 3. Generate your video

Attach `Timeline.json` (Android) or `location-history.json` (iOS) to your agent and prompt:

> Use `travel-timeline-video` to make my travel video for 2026.

Replace `2026` with any year, or say *"use the newest year"* to detect it automatically. The agent will parse your trips, render the cumulative route animation with city zooms, and return an MP4 video.

See [SKILL.md](SKILL.md) for customization options and troubleshooting.

## Privacy and accuracy

- **Local processing:** Your Timeline JSON stays on your machine. Satellite tile requests reveal only approximate map areas to Esri.
- **Location sensitivity:** Generated videos and previews may show home or work locations—keep personal exports, caches, and renders out of Git.
- **Estimates:** City names are matched offline using [GeoNames](https://www.geonames.org/). Flight arcs are illustrative, and gaps in recorded routes may be connected visually.
