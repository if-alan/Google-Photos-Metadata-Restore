# fix_google_photos_exif

A small Python script to embed metadata from **Google Photos Takeout** JSON sidecar files back into the actual photo/video files (EXIF / QuickTime tags), so the original capture date, GPS, and description show up correctly in Finder, macOS Photos, Apple Photos, Windows Explorer, Google Photos re-uploads, and other apps.

> No image re-encoding. Metadata is written in place via [ExifTool](https://exiftool.org/).

---

## Why this exists

When you export photos from Google Photos via **Google Takeout**, the metadata (capture time, GPS, description) is delivered in separate `.json` files instead of being written into the photo itself. As a result:

- Finder / Explorer shows the **download date** (e.g. 2024) instead of the original date.
- Photos appear in the wrong order in gallery apps.
- GPS and descriptions are invisible to most third-party apps.

This script fixes that by walking each Takeout year folder, reading the JSON sidecar for every photo/video, and writing the values directly into EXIF / QuickTime tags.

---

## Requirements

- **Python 3.7+** (uses only the standard library — no `pip install` needed).
- **ExifTool**:

  | Platform | Install command |
  |---|---|
  | macOS | `brew install exiftool` |
  | Debian / Ubuntu | `sudo apt install libimage-exiftool-perl` |
  | Windows | [Download installer](https://exiftool.org/) |

---

## Supported folder layout

Designed for the standard Google Takeout layout — one folder per year:

```
Photos from 2015/
├── IMG_7714.JPG
├── IMG_7714.JPG.supplemental-metadata.json
├── DSC_0421.MOV
├── DSC_0421.MOV.supplemental-metadata.json
└── ...
```

Each media file has a matching JSON sidecar. The script reads the `title` field inside each JSON to locate the media file, so even if Takeout truncates the sidecar filename (e.g. `.supplemental-meta.json`) it still matches correctly.

**Supported formats:** `.JPG` `.JPEG` `.PNG` `.MOV` `.MP4` `.M4V` `.AVI` `.3GP`

---

## Usage

```bash
python3 fix_google_photos_exif.py <folder> [--dry-run] [--keep-backups]
```

### 1. Dry run (safe — reports only)

Always start with a dry run to inspect the commands the script would execute:

```bash
python3 fix_google_photos_exif.py "~/Downloads/Takeout/Google Photos/Photos from 2015" --dry-run
```

Sample output:

```
Found 242 JSON metadata file(s) in: .../Photos from 2015
DRY RUN — no files will be modified.

[1/242] Processing: IMG_7714.JPG
  Command: exiftool -DateTimeOriginal=2015:05:27 08:55:45 -CreateDate=2015:05:27 08:55:45 ...
```

### 2. Real run

```bash
python3 fix_google_photos_exif.py "~/Downloads/Takeout/Google Photos/Photos from 2015"
```

### 3. Keep backups (optional)

By default, ExifTool overwrites the file in place. To keep `*_original` backups (uses ~2× disk space), pass `--keep-backups`:

```bash
python3 fix_google_photos_exif.py "~/Downloads/Takeout/Google Photos/Photos from 2015" --keep-backups
```

---

## What the script does

| Step | Detail |
|---|---|
| Scan JSON | Walks every `*.json` in the folder and reads `title` to locate the media file. |
| Write `DateTimeOriginal` / `CreateDate` | From `photoTakenTime.timestamp` (Unix epoch → EXIF format). |
| Write QuickTime tags for video | `CreateDate`, `MediaCreateDate`, `TrackCreateDate`. |
| Write GPS *(if present)* | Uses `geoDataExif` if available (camera-recorded), falls back to `geoData`. Skips when lat/lon are both 0. |
| Write description *(if present)* | Sets `ImageDescription` and IPTC `Caption-Abstract`. |
| Sync filesystem timestamps | After EXIF writes, sets each file's `FileCreateDate` / `FileModifyDate` to match EXIF so Finder / Explorer show the correct date. |

Exit code is `0` on success, `1` if any file produced an error. Errors are streamed to `stderr` immediately and also summarized at the end.

---

## Verifying results

**Terminal:**
```bash
exiftool "/path/to/photo.JPG" | grep -E "Date/Time Original|Create Date|GPS"
```

**macOS Finder:** Right-click → *Get Info* → check **Created** and **Modified**.

**Apple Photos:** Re-import the file — it should appear on the original date in your timeline.

---

## Notes & gotchas

- **No quality loss.** ExifTool writes metadata only; the JPEG bitstream is not re-encoded.
- **UTC timestamps.** Google stores `photoTakenTime` in UTC. Photos taken in Indonesia (WIB = UTC+7) will display 7 hours earlier when shown as UTC. Most apps display in your local timezone automatically.
- **Disk space.** ExifTool needs free disk space roughly equal to the size of each file it rewrites. For large videos (1 GB+), make sure the disk has headroom — the script prints a warning if free space is under 500 MB.
- **Idempotent.** Re-running the script on already-processed files is safe; it just overwrites with the same values.

---

## License

[MIT](LICENSE) — use freely, no warranty.
