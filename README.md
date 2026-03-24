# DJ Music Organizer

A Python script that scans a music library, identifies the genre of each track, and copies it into a matching genre folder inside a destination directory — purpose-built for DJs organizing large collections.

No paid API keys required. Comes with an optional terminal UI.

---

## Files

| File | Description |
|---|---|
| `dj_organizer.py` | Core script — run this directly from the command line |
| `dj_organizer_tui.py` | Optional terminal UI — interactive setup, live progress, results screen |

Both files must be in the same folder.

---

## Requirements

- Python 3.10 or newer
- `mutagen` — reads embedded audio tags

```bash
pip install mutagen
```

To check your Python version:

```bash
python3 --version
```

---

## Setup

### Option A — Global install (simplest)

```bash
pip install mutagen
python3 dj_organizer.py --source "/your/music" --dest "/your/dj_library"
```

### Option B — Virtual environment (recommended)

```bash
# Create and activate the venv
python3 -m venv dj-env
source dj-env/bin/activate        # Mac / Linux
dj-env\Scripts\activate           # Windows

# Install dependencies
pip install mutagen

# Verify everything is wired up correctly
which python3        # should show the venv path
which pip            # should show the venv path
pip show mutagen     # should show the package location inside the venv
python3 dj_organizer.py --help
```

---

## Usage

### Command line

```bash
# Always do a dry run first — no files are copied, just a preview
python3 dj_organizer.py --source "/path/to/music" --dest "/path/to/dj_library" --dry-run

# Full run
python3 dj_organizer.py --source "/path/to/music" --dest "/path/to/dj_library"

# With MusicBrainz as an extra fallback
python3 dj_organizer.py --source "/path/to/music" --dest "/path/to/dj_library" --brainz

# Offline mode — embedded tags only, no internet
python3 dj_organizer.py --source "/path/to/music" --dest "/path/to/dj_library" --offline

# Clear the API results cache and start fresh
python3 dj_organizer.py --source "/path/to/music" --dest "/path/to/dj_library" --clear-cache

# Verbose output for troubleshooting
python3 dj_organizer.py --source "/path/to/music" --dest "/path/to/dj_library" --log DEBUG
```

### Terminal UI

```bash
python3 dj_organizer_tui.py
```

The TUI walks you through all the same options in an interactive form, then shows a live progress view and a results summary. No arguments needed — everything is configured on screen.

**TUI controls:**

| Key | Action |
|---|---|
| `Tab` / `↓` | Next field |
| `Shift+Tab` / `↑` | Previous field |
| `Space` or `Enter` | Toggle checkbox / activate button |
| `Enter` on a path field | Opens inline text editor |
| `↑` / `↓` on summary screen | Scroll results |
| `Q` | Quit |

---

## All flags

| Flag | Description |
|---|---|
| `--source` | Path to your source music folder (required) |
| `--dest` | Path to the destination DJ library folder (required) |
| `--dry-run` | Preview what would happen without copying anything |
| `--brainz` | Enable MusicBrainz as an extra fallback after iTunes |
| `--offline` | Skip all online lookups — use embedded tags only |
| `--clear-cache` | Delete the saved API cache and start fresh |
| `--log` | Logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR` (default: `INFO`) |

---

## How it works

### Genre detection pipeline

For each track, the script tries these steps in order and stops as soon as one succeeds:

```
1. Embedded tag  →  reads ID3 / Vorbis / MP4 genre metadata from the file itself
2. Cache         →  checks local JSON cache for a previously looked-up result
3. iTunes API    →  free, no key required, searches by artist + title
4. MusicBrainz   →  free, no key required, community-voted tags (requires --brainz)
5. Fallback      →  Unsorted/
```

Tags are read in parallel across 8 threads before the main loop starts, so large libraries scan quickly. Files that have already been copied at the correct size are skipped on re-runs.

### API cache

API results are saved to `.dj_cache.json` inside your destination folder after every run. On subsequent runs, any track that was already looked up is answered instantly from the cache with no network call. Tracks that couldn't be identified are also cached as `Unsorted` so the script doesn't waste time retrying them.

Use `--clear-cache` to wipe the cache and re-query everything from scratch.

### File handling

- **Originals are never modified or deleted.** The script always copies, never moves.
- **Duplicate filenames are overwritten.** If two tracks share the same filename, only one copy is kept, saving storage.
- **Track numbers are stripped from filenames.** Files like `21. ASAP.mp3` or `04 - Song.mp3` are copied as `ASAP.mp3` and `Song.mp3`.
- **Filename collisions across subfolders are handled safely.** Files already present at the correct size are skipped.

### Supported audio formats

`.mp3` `.flac` `.wav` `.aiff` `.aif` `.ogg` `.m4a` `.mp4` `.wma` `.opus` `.ape` `.alac`

---

## Output folder structure

```
DJ_Library/
  House/
    Deep House/
    Tech House/
    Progressive House/
    Afro House/
    Funky House/
    Tribal House/
    Vocal House/
    Melodic House/
    Electro House/
  Techno/
  Trance/
  Drum and Bass/
  Dubstep/
  Hip-Hop/
  R&B/
  Pop/
  Electronic/
  Funk/
  Disco/
  Reggae/
  Latin/
  Jazz/
  Afrobeats/
  Ambient/
  Rock/
  Metal/
  Classical/
  Country/
  World/
  Unsorted/
  .dj_cache.json
```

Folders are only created when a track actually gets sorted into them — empty genre folders are never made.

A plain `house` tag lands directly in `House/`. A specific tag like `deep house` lands in `House/Deep House/`.

---

## Genres and aliases

The script recognises a wide range of genre strings and maps them to the folders above. Some examples:

| Raw tag or API result | Sorted into |
|---|---|
| `deep house`, `organic house`, `soulful house` | `House/Deep House/` |
| `tech house`, `jackin house` | `House/Tech House/` |
| `melodic house & techno` | `House/Melodic House/` |
| `house`, `dance`, `dance music` | `House/` |
| `dnb`, `d&b`, `jungle`, `neurofunk` | `Drum and Bass/` |
| `psytrance`, `goa trance` | `Trance/` |
| `rnb`, `neo soul`, `rhythm and blues` | `R&B/` |
| `edm`, `idm`, `trip hop`, `chillout` | `Electronic/` |
| `trap`, `boom bap`, `lofi`, `urban` | `Hip-Hop/` |
| `nu disco`, `italo disco` | `Disco/` |
| `dancehall`, `reggaeton`, `dub` | `Reggae/` |
| Anything unrecognised | `Unsorted/` |

---

## Adding custom genres or aliases

Open `dj_organizer.py` and find the `DJ_GENRES` dictionary near the top.

**Add an alias to an existing genre:**
```python
"Techno": [
    "techno", "industrial techno", ...,
    "your custom alias here",    # <- add here
],
```

**Add a brand new genre folder:**
```python
"Hardstyle": [
    "hardstyle", "hardcore", "gabber", "rawstyle",
],
```

**Add a House sub-genre folder:**
```python
# Find HOUSE_SUBGENRES near the top of the file
"Bass House": [
    "bass house",
],
```

After saving, re-run the script. New genres take effect immediately. If you want to re-sort tracks that previously landed in `Unsorted/`, use `--clear-cache` so the script re-queries them rather than reading the cached `Unsorted` result.

---

## Troubleshooting

**`mutagen` not installed warning**
Tag-based detection is disabled. Run `pip install mutagen` and try again.

**Tracks landing in Unsorted/**
This means the file had no usable genre tag, iTunes couldn't find it, and MusicBrainz (if enabled) also drew a blank. Common causes are obscure releases, DJ white labels, bootlegs, or files with completely empty metadata. Try running with `--brainz` for better coverage, or sort them manually.

**Script is slow**
Most of the runtime is enforced API rate limiting — iTunes requires a 3-second gap between calls, MusicBrainz requires 1 second. Tracks resolved from embedded tags or the local cache are instant. On re-runs, the cache means only genuinely new tracks hit the APIs.

**Re-running after adding new genres**
If you've added new aliases to `DJ_GENRES` and want to re-sort tracks that previously went to `Unsorted/`, run with `--clear-cache` so cached `Unsorted` results are discarded and the tracks are looked up again.

**TUI not displaying correctly**
The TUI requires a terminal window of at least 80×24. If colours look wrong, make sure your terminal supports 256 colours (`export TERM=xterm-256color`).

**Verifying your venv is active**
```bash
which python3   # should contain your venv folder name in the path
which pip       # same
pip show mutagen
```
If either points to a system path, activate your venv first:
```bash
source dj-env/bin/activate     # Mac / Linux
dj-env\Scripts\activate        # Windows
```
