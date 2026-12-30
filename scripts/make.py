# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.6.0", "opencv-python-headless==5.1.0.95", "pillow==13.0.0", "geonamescache==3.0.2", "imageio-ffmpeg==0.8.2", "tzdata"]
# ///
"""Import a user-selected Android export and create a cumulative travel film."""

import argparse, json, os, shutil, subprocess, tempfile, sys
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]


def pull(serial, remote, dest):
    if not shutil.which("adb"):
        raise SystemExit("Install Android SDK Platform-Tools and put adb on PATH.")
    result = subprocess.check_output(["adb", "devices"], text=True)
    devices = {
        row.split()[0]: row.split()[1]
        for row in result.splitlines()
        if "\t" in row and len(row.split()) >= 2
    }
    if not devices:
        raise SystemExit(
            "No phone found. Connect by USB with debugging enabled, then unlock and authorize this computer."
        )
    if not serial:
        if len(devices) != 1:
            raise SystemExit(
                "Multiple devices. Choose one from adb devices and supply --serial."
            )
        serial = next(iter(devices))
    if devices.get(serial) != "device":
        raise SystemExit(
            "Selected device unavailable or unauthorized. Unlock it, approve the USB debugging prompt and reconnect."
        )
    p = Path(remote)
    if (
        not remote.startswith(
            (
                "/sdcard/Download/",
                "/sdcard/Documents/",
                "/storage/emulated/0/Download/",
                "/storage/emulated/0/Documents/",
            )
        )
        or ".." in p.parts
        or p.suffix.lower() != ".json"
    ):
        raise SystemExit(
            "Choose one exported JSON under Android Downloads or Documents."
        )
    if subprocess.run(
        ["adb", "-s", serial, "pull", remote, str(dest)], capture_output=True
    ).returncode:
        raise SystemExit(
            "Could not pull export. Check the exact filename in Files. Use --remote for renamed exports or --input for a local copy."
        )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--adb", action="store_true")
    src.add_argument("--input", type=Path)
    ap.add_argument("--serial")
    ap.add_argument("--remote", default="/sdcard/Download/Timeline.json")
    ap.add_argument("--year", type=int)
    ap.add_argument("--title")
    ap.add_argument(
        "--timezone", help="IANA display timezone, defaults to export offsets"
    )
    ap.add_argument("--style", type=Path, default=ROOT / "assets/style.json")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--cache", type=Path)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--inspect",
        action="store_true",
        help="Check itinerary locally without requesting imagery",
    )
    mode.add_argument(
        "--preview", action="store_true", help="Render a small contact sheet"
    )
    mode.add_argument(
        "--offline", action="store_true", help="Use previously cached imagery only"
    )
    args = ap.parse_args()
    if os.name == "posix":
        os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="timeline-") as d:
        file = args.input
        if args.adb:
            file = Path(d) / "export.json"
            pull(args.serial, args.remote, file)
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict) or not isinstance(
            raw.get("semanticSegments"), list
        ):
            raise SystemExit(
                "Expected Android Timeline JSON containing semanticSegments. Export from Android Location settings."
            )
        years = sorted(
            {s["startTime"][:4] for s in raw["semanticSegments"] if s.get("startTime")}
        )
        if not years:
            raise SystemExit("No Timeline records in this export.")
        year = str(args.year or years[-1])
        if year not in years:
            raise SystemExit("Available years: " + ", ".join(years))
        print("Using", year, "of", ", ".join(years), flush=True)
        from plan import build

        style = json.loads(args.style.read_text(encoding="utf8"))
        if args.title:
            style["title"] = args.title
        config = build(raw, year, style)
        print(" → ".join(config["names"][s[0]] for s in config["stops"]))
        print(
            len(config["flights"]),
            "flights,",
            config["data"]["days_count"],
            "recorded days,",
            config["data"]["total_km"],
            "km",
        )
        if args.inspect:
            return
        out = args.output or Path(
            "Journey_" + year + ("_preview.jpg" if args.preview else ".mp4")
        )
        if out.exists():
            raise SystemExit("Output exists. Choose a new --output.")
        if out.suffix.lower() not in ([".jpg", ".png"] if args.preview else [".mp4"]):
            raise SystemExit("Expected .jpg or .png for preview, .mp4 for movie.")
        out.parent.mkdir(parents=True, exist_ok=True)
        config.update(
            output=str(out.resolve()),
            cache=str((args.cache or Path(d)).resolve()),
            timezone=args.timezone,
            offline=args.offline,
            preview=args.preview,
        )
        job = Path(d) / "job.json"
        job.write_text(json.dumps(config), encoding="utf8")
        subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "film.py"), str(job)],
            check=True,
        )
        print(out.resolve())


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Timeline job failed: {exc}")
