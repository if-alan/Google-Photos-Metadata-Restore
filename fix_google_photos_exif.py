#!/usr/bin/env python3
"""
fix_google_photos_exif.py
Embed Google Photos Takeout JSON metadata into photo/video EXIF data.

Prerequisites:
    brew install exiftool   # macOS
    sudo apt install libimage-exiftool-perl   # Debian/Ubuntu

Usage:
    python3 fix_google_photos_exif.py <folder> [--dry-run] [--keep-backups]
"""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SUPPORTED_EXTS = (".JPG", ".JPEG", ".PNG", ".MOV", ".MP4", ".M4V", ".AVI", ".3GP")
VIDEO_EXTS = (".MOV", ".MP4", ".M4V", ".AVI", ".3GP")


def check_exiftool() -> None:
    if shutil.which("exiftool") is None:
        print(
            "ERROR: exiftool not found. Install it first:\n"
            "  macOS:        brew install exiftool\n"
            "  Debian/Ubuntu: sudo apt install libimage-exiftool-perl",
            file=sys.stderr,
        )
        sys.exit(1)


def timestamp_to_exif(unix_ts: int) -> str:
    dt = datetime.fromtimestamp(unix_ts, tz=timezone.utc)
    return dt.strftime("%Y:%m:%d %H:%M:%S")


def build_exiftool_args(photo_path: Path, metadata: dict, keep_backups: bool) -> list:
    ts = int(metadata["photoTakenTime"]["timestamp"])
    exif_dt = timestamp_to_exif(ts)

    is_video = photo_path.suffix.upper() in VIDEO_EXTS

    args = ["exiftool"]

    if is_video:
        args += [
            f"-CreateDate={exif_dt}",
            f"-MediaCreateDate={exif_dt}",
            f"-TrackCreateDate={exif_dt}",
        ]
    else:
        args += [
            f"-DateTimeOriginal={exif_dt}",
            f"-CreateDate={exif_dt}",
        ]

    # Prefer geoDataExif (camera-recorded) over geoData (Google-enriched)
    geo = metadata.get("geoDataExif") or metadata.get("geoData", {})
    lat = geo.get("latitude", 0.0)
    lon = geo.get("longitude", 0.0)
    alt = geo.get("altitude", 0.0)

    if lat != 0.0 or lon != 0.0:
        lat_ref = "N" if lat >= 0 else "S"
        lon_ref = "E" if lon >= 0 else "W"
        args += [
            f"-GPSLatitude={abs(lat)}",
            f"-GPSLatitudeRef={lat_ref}",
            f"-GPSLongitude={abs(lon)}",
            f"-GPSLongitudeRef={lon_ref}",
            f"-GPSAltitude={abs(alt)}",
            f"-GPSAltitudeRef={'0' if alt >= 0 else '1'}",
        ]

    description = metadata.get("description", "").strip()
    if description:
        args += [
            f"-ImageDescription={description}",
            f"-Caption-Abstract={description}",
        ]

    if not keep_backups:
        args.append("-overwrite_original")

    args.append(str(photo_path))
    return args


def warn_low_disk(folder: Path, threshold_mb: int = 500) -> None:
    try:
        free_bytes = shutil.disk_usage(folder).free
    except OSError:
        return
    free_mb = free_bytes // (1024 * 1024)
    if free_mb < threshold_mb:
        print(
            f"WARNING: Only {free_mb} MB free on the target disk. "
            f"Large files may fail to write (exiftool needs temp space "
            f"equal to file size).",
            file=sys.stderr,
        )


def process_folder(folder: Path, dry_run: bool, keep_backups: bool) -> int:
    json_files = sorted(folder.glob("*.json"))
    total = len(json_files)

    if total == 0:
        print(f"No JSON files found in: {folder}")
        return 0

    print(f"Found {total} JSON metadata file(s) in: {folder}")
    if dry_run:
        print("DRY RUN — no files will be modified.\n")
    else:
        warn_low_disk(folder)

    ok = 0
    skipped = 0
    errors = []

    for i, json_path in enumerate(json_files, start=1):
        try:
            with open(json_path, encoding="utf-8") as fh:
                metadata = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            msg = f"[{i}/{total}] Failed to read JSON {json_path.name}: {exc}"
            print(f"ERROR: {msg}", file=sys.stderr)
            errors.append(msg)
            continue

        title = metadata.get("title", "").strip()
        if not title:
            msg = f"[{i}/{total}] JSON has no title: {json_path.name}"
            print(f"ERROR: {msg}", file=sys.stderr)
            errors.append(msg)
            continue

        photo_path = folder / title

        if not photo_path.exists():
            msg = f"[{i}/{total}] Photo not found: {title}"
            print(f"WARN:  {msg}", file=sys.stderr)
            errors.append(msg)
            skipped += 1
            continue

        ext = photo_path.suffix.upper()
        if ext not in SUPPORTED_EXTS:
            msg = f"[{i}/{total}] Unsupported format, skipped: {title}"
            print(f"WARN:  {msg}", file=sys.stderr)
            errors.append(msg)
            skipped += 1
            continue

        print(f"[{i}/{total}] Processing: {title}")

        exiftool_args = build_exiftool_args(photo_path, metadata, keep_backups)

        if dry_run:
            print(f"  Command: {' '.join(exiftool_args)}\n")
            ok += 1
            continue

        result = subprocess.run(exiftool_args, capture_output=True, text=True)

        if result.returncode != 0:
            msg = f"[{i}/{total}] exiftool error on {title}: {result.stderr.strip()}"
            print(f"ERROR: {msg}", file=sys.stderr)
            errors.append(msg)
        else:
            ok += 1

    print("\n" + "=" * 60)
    print(f"Done. {ok} succeeded, {skipped} skipped, {len(errors)} error(s).")

    if errors:
        print("\nIssues encountered:")
        for err in errors:
            print(f"  {err}")

    # Sync filesystem Created/Modified dates to match EXIF so Finder/Explorer
    # shows the correct date (not the download date).
    if ok > 0 and not dry_run:
        print("\nSyncing filesystem timestamps with EXIF...")
        sync_result = subprocess.run(
            [
                "exiftool",
                "-FileModifyDate<DateTimeOriginal",
                "-FileModifyDate<CreateDate",
                "-FileCreateDate<DateTimeOriginal",
                "-FileCreateDate<CreateDate",
                "-overwrite_original",
                str(folder),
            ],
            capture_output=True,
            text=True,
        )
        if sync_result.returncode != 0:
            print(
                f"  WARN: filesystem date sync had issues: "
                f"{sync_result.stderr.strip()}",
                file=sys.stderr,
            )
        else:
            print("  Filesystem dates synced.")

    return 0 if not errors else 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Embed Google Photos Takeout JSON metadata into EXIF.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Example:\n"
        "  python3 fix_google_photos_exif.py "
        "'~/Downloads/Takeout/Google Photos/Photos from 2015' --dry-run",
    )
    parser.add_argument(
        "folder",
        help="Path to a Google Takeout 'Photos from YYYY' folder.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the exiftool commands without modifying any files.",
    )
    parser.add_argument(
        "--keep-backups",
        action="store_true",
        help="Keep *_original backup files created by exiftool "
        "(default: overwrite in place).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    check_exiftool()

    folder = Path(args.folder).expanduser().resolve()
    if not folder.exists():
        print(f"ERROR: Folder not found: {folder}", file=sys.stderr)
        sys.exit(1)
    if not folder.is_dir():
        print(f"ERROR: Not a directory: {folder}", file=sys.stderr)
        sys.exit(1)

    exit_code = process_folder(
        folder, dry_run=args.dry_run, keep_backups=args.keep_backups
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
