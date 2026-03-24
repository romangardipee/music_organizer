#!/usr/bin/env python3
"""
DJ Music Organizer
==================
Scans a source folder (recursively), determines each track's genre,
and copies it into the closest-matching genre sub-folder inside a
destination directory.

Genre detection pipeline (no API keys required):
  1. Embedded metadata tag  (ID3 / Vorbis / MP4)
  2. iTunes Search API      (free, no key, returns primaryGenreName)
  3. MusicBrainz API        (free, no key, community genre tags)
  4. Fallback               -> "Unsorted" folder

Performance features:
  - Persistent JSON cache: API results saved to disk and reused across runs
  - Parallel tag reading: multiple files scanned simultaneously
  - Skip unchanged files: files already copied at correct size are skipped

Dependencies (install once):
  pip install mutagen

Usage:
  # Dry-run - preview without copying anything
  python dj_organizer.py --source /path/to/music --dest /path/to/dj_library --dry-run

  # Full run
  python dj_organizer.py --source /path/to/music --dest /path/to/dj_library

  # Skip online lookups (tag-only, fully offline)
  python dj_organizer.py --source /path/to/music --dest /path/to/dj_library --offline

  # Clear the API cache and start fresh
  python dj_organizer.py --source /path/to/music --dest /path/to/dj_library --clear-cache

  # Verbose logging
  python dj_organizer.py --source /path/to/music --dest /path/to/dj_library --log DEBUG
"""

import argparse
import json
import logging
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# optional: mutagen (audio tag reading)
try:
    from mutagen import File as MutagenFile
    HAS_MUTAGEN = True
except ImportError:
    HAS_MUTAGEN = False

def _check_mutagen() -> None:
    """Warn if mutagen is not installed. Called by main() and the GUI worker."""
    if not HAS_MUTAGEN:
        print(
            "[WARNING] 'mutagen' not installed - tag-based genre detection disabled.\n"
            "          Run:  pip install mutagen\n"
        )


# -----------------------------------------------------------------------------
#  House sub-genre taxonomy
#  Keys   = sub-folder name created inside House/
#  Values = aliases that map to this sub-folder
# -----------------------------------------------------------------------------
HOUSE_SUBGENRES: dict[str, list[str]] = {
    "Deep House": [
        "deep house", "organic house", "soulful house",
    ],
    "Tech House": [
        "tech house", "jackin house",
    ],
    "Progressive House": [
        "progressive house",
    ],
    "Afro House": [
        "afro house", "afropop house",
    ],
    "Funky House": [
        "funky house", "funky", "chicago house",
    ],
    "Tribal House": [
        "tribal house", "tribal",
    ],
    "Vocal House": [
        "vocal house",
    ],
    "Melodic House": [
        "melodic house", "melodic house & techno",
    ],
    "Electro House": [
        "electro house", "big room house", "big room",
    ],
}

HOUSE_SUBGENRE_ALIAS_MAP: dict[str, str] = {}
for _subfolder, _aliases in HOUSE_SUBGENRES.items():
    HOUSE_SUBGENRE_ALIAS_MAP[_subfolder.lower()] = _subfolder
    for _alias in _aliases:
        HOUSE_SUBGENRE_ALIAS_MAP[_alias.lower()] = _subfolder

HOUSE_GENERIC_ALIASES = {"house", "dance", "dance music"}


# -----------------------------------------------------------------------------
#  DJ-centric genre taxonomy
# -----------------------------------------------------------------------------
DJ_GENRES: dict[str, list[str]] = {
    "House": [
        "house", "dance", "dance music",
    ],
    "Techno": [
        "techno", "industrial techno", "melodic techno", "dark techno",
        "detroit techno", "minimal techno", "acid techno", "hard techno",
    ],
    "Trance": [
        "trance", "progressive trance", "psytrance", "psy-trance",
        "uplifting trance", "vocal trance", "tech trance", "goa trance",
    ],
    "Drum and Bass": [
        "drum and bass", "drum & bass", "dnb", "d&b", "jungle",
        "neurofunk", "liquid dnb", "liquid funk", "jump up", "ragga jungle",
    ],
    "Dubstep": [
        "dubstep", "brostep", "riddim", "future bass", "melodic dubstep",
    ],
    "Hip-Hop": [
        "hip-hop", "hip hop", "rap", "trap", "boom bap", "lo-fi hip hop",
        "lo fi", "lofi", "old school hip hop", "gangsta rap", "urban",
    ],
    "R&B": [
        "r&b", "r and b", "rnb", "rhythm and blues", "neo soul", "soul",
        "contemporary r&b",
    ],
    "Pop": [
        "pop", "dance pop", "electropop", "synth-pop", "synthpop",
        "indie pop", "art pop", "dream pop", "pop music",
    ],
    "Electronic": [
        "electronic", "electronica", "idm", "ambient electronic",
        "downtempo", "chillout", "chill out", "trip hop",
        "experimental electronic", "edm", "electronic dance music",
    ],
    "Funk": [
        "funk", "nu funk", "neo funk", "p-funk", "afrofunk",
    ],
    "Disco": [
        "disco", "nu disco", "nudisco", "italo disco",
    ],
    "Reggae": [
        "reggae", "dancehall", "dub", "reggaeton", "ska",
    ],
    "Latin": [
        "latin", "salsa", "cumbia", "bachata", "bossa nova",
        "samba", "merengue", "latin pop",
    ],
    "Jazz": [
        "jazz", "jazz funk", "jazz fusion", "nu jazz", "acid jazz",
        "bebop", "swing",
    ],
    "Afrobeats": [
        "afrobeats", "afrobeat", "afro pop", "afropop",
        "afro soul", "highlife",
    ],
    "Ambient": [
        "ambient", "dark ambient", "drone", "new age", "space music",
    ],
    "Rock": [
        "rock", "indie rock", "alternative rock", "alt rock", "alternative",
        "classic rock", "punk rock", "psychedelic rock", "hard rock",
    ],
    "Metal": [
        "metal", "heavy metal", "death metal", "black metal",
        "thrash metal", "doom metal",
    ],
    "Classical": [
        "classical", "orchestral", "opera", "chamber music",
        "baroque", "contemporary classical",
    ],
    "Country": [
        "country", "country pop", "bluegrass", "americana",
    ],
    "World": [
        "world", "world music", "ethnic", "folk", "afro", "celtic",
        "middle eastern", "asian",
    ],
    "Unsorted": [],
}

AUDIO_EXTENSIONS = {
    ".mp3", ".flac", ".wav", ".aiff", ".aif", ".ogg",
    ".m4a", ".mp4", ".wma", ".opus", ".ape", ".alac",
}

# Number of threads used for parallel tag reading
TAG_WORKERS = 8


# -----------------------------------------------------------------------------
#  Genre normalisation
# -----------------------------------------------------------------------------

def _build_alias_map() -> dict[str, str]:
    m: dict[str, str] = {}
    for canonical, aliases in DJ_GENRES.items():
        m[canonical.lower()] = canonical
        for alias in aliases:
            m[alias.lower()] = canonical
    return m


ALIAS_MAP = _build_alias_map()

# Pre-compiled regexes (module-level, compiled once)
_WORD_RE        = re.compile(r"[a-z0-9&]+")
_TRACK_NUM_RE   = re.compile(r'^\d{1,3}(?:\.\s+|\s+-\s*|-\s+|\s+)')


def _words(s: str) -> set[str]:
    return set(_WORD_RE.findall(s.lower()))


def normalize_genre(raw: str) -> str:
    """
    Map a raw genre string to a folder path string, or 'Unsorted'.
    House sub-genres return e.g. 'House/Tech House'.
    Generic house tags return 'House' (no sub-folder).

    Matching priority:
      1. Exact match - house sub-genre aliases
      2. Exact match - general genre aliases
      3. Word-set subset match - house sub-genres (most specific first)
      4. Word-set subset match - general genres
      5. Unsorted
    """
    if not raw:
        return "Unsorted"
    clean = raw.strip().lower()
    raw_words = _words(clean)

    if clean in HOUSE_SUBGENRE_ALIAS_MAP:
        return f"House/{HOUSE_SUBGENRE_ALIAS_MAP[clean]}"

    if clean in ALIAS_MAP:
        return ALIAS_MAP[clean]

    for alias, subfolder in sorted(
        HOUSE_SUBGENRE_ALIAS_MAP.items(), key=lambda x: -len(x[0])
    ):
        alias_words = _words(alias)
        if alias_words and alias_words.issubset(raw_words):
            return f"House/{subfolder}"

    for alias, canonical in sorted(ALIAS_MAP.items(), key=lambda x: -len(x[0])):
        alias_words = _words(alias)
        if alias_words and alias_words.issubset(raw_words):
            return canonical

    return "Unsorted"


# -----------------------------------------------------------------------------
#  Persistent API cache
#  Saved as JSON to <dest>/.dj_cache.json
#  Key format: "artist|title" (lowercased)
#  Value: mapped genre string e.g. "House/Tech House"
# -----------------------------------------------------------------------------

_cache: dict[str, str] = {}
_cache_path: Path | None = None
_cache_dirty = False
_cache_lock = threading.Lock()


def cache_init(dest: Path, clear: bool = False) -> None:
    global _cache, _cache_path, _cache_dirty
    _cache_path = dest / ".dj_cache.json"
    if clear and _cache_path.exists():
        _cache_path.unlink()
        logging.info("Cache cleared.")
    if _cache_path.exists():
        try:
            _cache = json.loads(_cache_path.read_text(encoding="utf-8"))
            logging.info("Cache loaded        : %d entries from %s", len(_cache), _cache_path)
        except (json.JSONDecodeError, OSError):
            _cache = {}
    else:
        _cache = {}
    _cache_dirty = False


def cache_get(artist: str, title: str) -> str | None:
    key = f"{artist.lower()}|{title.lower()}"
    with _cache_lock:
        return _cache.get(key)


def cache_set(artist: str, title: str, genre: str) -> None:
    global _cache_dirty
    key = f"{artist.lower()}|{title.lower()}"
    with _cache_lock:
        if _cache.get(key) != genre:
            _cache[key] = genre
            _cache_dirty = True


def cache_save() -> None:
    global _cache_dirty
    if not _cache_dirty or _cache_path is None:
        return
    try:
        _cache_path.parent.mkdir(parents=True, exist_ok=True)
        _cache_path.write_text(
            json.dumps(_cache, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logging.info("Cache saved         : %d entries -> %s", len(_cache), _cache_path)
        _cache_dirty = False
    except OSError as e:
        logging.warning("Could not save cache: %s", e)


# -----------------------------------------------------------------------------
#  File utilities
# -----------------------------------------------------------------------------

def find_audio_files(source_dir: Path) -> list[Path]:
    files = []
    for root, _, filenames in os.walk(source_dir):
        for fn in filenames:
            p = Path(root) / fn
            if p.suffix.lower() in AUDIO_EXTENSIONS:
                files.append(p)
    return sorted(files)


def strip_track_number(filename: str) -> str:
    """
    Remove leading track numbers from a filename, keeping the extension.

    Matches patterns like:
      "01. Song.mp3"   -> "Song.mp3"
      "1. Song.mp3"    -> "Song.mp3"
      "21. ASAP.mp3"   -> "ASAP.mp3"
      "04 - Song.mp3"  -> "Song.mp3"
      "4 Song.mp3"     -> "Song.mp3"
      "Song.mp3"       -> "Song.mp3"   (unchanged)
      "1999.mp3"       -> "1999.mp3"   (unchanged - year not a track number)
      "2Pac - X.mp3"   -> "2Pac - X.mp3" (unchanged - not leading digits)
    """
    p = Path(filename)
    stem, suffix = p.stem, p.suffix
    cleaned = _TRACK_NUM_RE.sub("", stem).strip()
    return filename if not cleaned else cleaned + suffix


def safe_copy(src: Path, dest_dir: Path, dry_run: bool) -> tuple[Path, bool, str | None]:
    """
    Copy src into dest_dir, overwriting any file with the same name.
    Strips leading track numbers from the filename before copying.
    Returns (destination_path, was_duplicate, new_name_if_renamed).
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    clean_name = strip_track_number(src.name)
    renamed = clean_name if clean_name != src.name else None
    dest = dest_dir / clean_name
    duplicate = dest.exists()
    if not dry_run:
        shutil.copy2(src, dest)
    return dest, duplicate, renamed


def already_copied(src: Path, dest_dir: Path) -> bool:
    """
    True if a file with the same name AND size already exists in dest_dir.
    Used to skip files unchanged since the last run.
    """
    clean_name = strip_track_number(src.name)
    dest = dest_dir / clean_name
    return dest.exists() and dest.stat().st_size == src.stat().st_size


# -----------------------------------------------------------------------------
#  Detection method 1 - Embedded audio tags (run in parallel)
# -----------------------------------------------------------------------------

def get_track_metadata(path: Path) -> dict[str, str]:
    meta = {"title": path.stem, "artist": ""}
    if not HAS_MUTAGEN:
        return meta
    try:
        audio = MutagenFile(path, easy=True)
        if audio:
            if audio.get("title"):
                meta["title"] = audio["title"][0]
            if audio.get("artist"):
                meta["artist"] = audio["artist"][0]
    except Exception:
        pass
    return meta


def read_tag(path: Path) -> tuple[Path, str | None, str | None, dict[str, str]]:
    """
    Read genre tag and metadata from a single file in one pass.
    Returns (path, mapped_genre_or_None, raw_tag_or_None, metadata_dict).
    """
    meta = {"title": path.stem, "artist": ""}
    if not HAS_MUTAGEN:
        return path, None, None, meta
    try:
        audio = MutagenFile(path, easy=True)
        if audio:
            if audio.get("title"):
                meta["title"] = audio["title"][0]
            if audio.get("artist"):
                meta["artist"] = audio["artist"][0]
            if audio.get("genre"):
                raw = audio["genre"][0].strip()
                mapped = normalize_genre(raw)
                if mapped != "Unsorted":
                    return path, mapped, raw, meta
                return path, None, raw, meta
    except Exception:
        pass
    return path, None, None, meta


def read_all_tags(
    files: list[Path],
) -> dict[Path, tuple[str | None, str | None, dict[str, str]]]:
    """
    Read tags from all files in parallel using a thread pool.
    Returns {path: (mapped_genre, raw_tag, metadata)}.
    """
    results: dict[Path, tuple[str | None, str | None, dict[str, str]]] = {}
    with ThreadPoolExecutor(max_workers=TAG_WORKERS) as pool:
        futures = {pool.submit(read_tag, f): f for f in files}
        for future in as_completed(futures):
            path, mapped, raw, meta = future.result()
            results[path] = (mapped, raw, meta)
    return results


# -----------------------------------------------------------------------------
#  Detection method 2 - iTunes Search API (free, no key)
# -----------------------------------------------------------------------------

ITUNES_BASE = "https://itunes.apple.com/search"
ITUNES_RATE_LIMIT = 3.1

_last_itunes_call = 0.0
_itunes_lock = threading.Lock()


def _itunes_get(params: dict) -> dict | None:
    global _last_itunes_call
    with _itunes_lock:
        elapsed = time.time() - _last_itunes_call
        if elapsed < ITUNES_RATE_LIMIT:
            time.sleep(ITUNES_RATE_LIMIT - elapsed)
        _last_itunes_call = time.time()

    url = f"{ITUNES_BASE}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "DJMusicOrganizer/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
        logging.debug("iTunes request failed: %s", e)
        return None


def genre_from_itunes(title: str, artist: str) -> str | None:
    queries = []
    if artist:
        queries.append(f"{artist} {title}")
    queries.append(title)

    for term in queries:
        data = _itunes_get({
            "term": term,
            "media": "music",
            "entity": "song",
            "limit": 5,
        })
        if not data:
            continue
        for result in data.get("results", []):
            mapped = normalize_genre(result.get("primaryGenreName", ""))
            if mapped != "Unsorted":
                logging.debug("iTunes: '%s' -> %s", term, mapped)
                return mapped

    return None


# -----------------------------------------------------------------------------
#  Detection method 3 - MusicBrainz (free, no key)
# -----------------------------------------------------------------------------

MB_BASE = "https://musicbrainz.org/ws/2"
MB_RATE_LIMIT = 1.1

_last_mb_call = 0.0
_mb_lock = threading.Lock()


def _mb_get(endpoint: str, params: dict) -> dict | None:
    global _last_mb_call
    with _mb_lock:
        elapsed = time.time() - _last_mb_call
        if elapsed < MB_RATE_LIMIT:
            time.sleep(MB_RATE_LIMIT - elapsed)
        _last_mb_call = time.time()

    url = f"{MB_BASE}/{endpoint}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "DJMusicOrganizer/2.0 (https://github.com/you/dj-organizer)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
        logging.debug("MusicBrainz request failed: %s", e)
        return None


def genre_from_musicbrainz(title: str, artist: str) -> str | None:
    query_parts = []
    if title:
        query_parts.append(f'recording:"{title}"')
    if artist:
        query_parts.append(f'artist:"{artist}"')
    if not query_parts:
        return None

    data = _mb_get("recording", {
        "query": " AND ".join(query_parts),
        "limit": 5,
        "fmt": "json",
        "inc": "tags",
    })
    if not data:
        return None

    for recording in data.get("recordings", []):
        for tag in sorted(recording.get("tags", []), key=lambda t: t.get("count", 0), reverse=True):
            mapped = normalize_genre(tag.get("name", ""))
            if mapped != "Unsorted":
                return mapped
        for credit in recording.get("artist-credit", []):
            for tag in sorted(
                credit.get("artist", {}).get("tags", []),
                key=lambda t: t.get("count", 0),
                reverse=True,
            ):
                mapped = normalize_genre(tag.get("name", ""))
                if mapped != "Unsorted":
                    return mapped

    return None


# -----------------------------------------------------------------------------
#  Main classification pipeline
# -----------------------------------------------------------------------------

def classify_track(
    path: Path,
    offline: bool,
    tag_data: tuple[str | None, str | None, dict[str, str]],
    use_brainz: bool = False,
) -> tuple[str, str]:
    """
    Returns (genre_folder, method_used).
    tag_data is pre-read by the parallel tag scanner: (mapped_genre, raw_tag, meta).
    use_brainz enables MusicBrainz as an extra fallback after iTunes.
    """
    mapped_genre, raw_tag, meta = tag_data
    title, artist = meta["title"], meta["artist"]

    # 1. Tag (already resolved in parallel scan)
    if mapped_genre:
        return mapped_genre, "tag"

    if offline:
        return "Unsorted", "fallback (offline)"

    # 2. Cache lookup
    cached = cache_get(artist, title)
    if cached is not None:
        return cached, "cache"

    # 3. iTunes
    itunes_result = genre_from_itunes(title, artist)
    if itunes_result:
        cache_set(artist, title, itunes_result)
        return itunes_result, "itunes"

    # 4. MusicBrainz (optional - enabled with --brainz)
    if use_brainz:
        mb_result = genre_from_musicbrainz(title, artist)
        if mb_result:
            cache_set(artist, title, mb_result)
            return mb_result, "musicbrainz"

    # 5. Unsorted — cache the miss so we don't retry on re-runs
    cache_set(artist, title, "Unsorted")
    return "Unsorted", "fallback"


# -----------------------------------------------------------------------------
#  Entry point
# -----------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Organize a DJ music library by genre (no API key required).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--source",      required=True, help="Source music folder")
    parser.add_argument("--dest",        required=True, help="Destination DJ library folder")
    parser.add_argument("--dry-run",     action="store_true",
                        help="Preview actions without copying any files")
    parser.add_argument("--offline",     action="store_true",
                        help="Use embedded tags only - skip all online lookups")
    parser.add_argument("--clear-cache", action="store_true",
                        help="Delete the API cache and start fresh")
    parser.add_argument("--brainz",      action="store_true",
                        help="Enable MusicBrainz as an extra fallback after iTunes")
    parser.add_argument("--log",         default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity (default: INFO)")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log),
        format="%(levelname)-8s %(message)s",
    )
    _check_mutagen()

    source = Path(args.source).resolve()
    dest   = Path(args.dest).resolve()

    if not source.is_dir():
        sys.exit(f"[ERROR] Source directory not found: {source}")

    dest.mkdir(parents=True, exist_ok=True)
    cache_init(dest, clear=args.clear_cache)

    pipeline = ["Tags (parallel)"]
    if not args.offline:
        pipeline += ["Cache", "iTunes"]
        if args.brainz:
            pipeline.append("MusicBrainz")
    else:
        pipeline.append("(offline - online lookups skipped)")

    logging.info("Detection pipeline : %s", " -> ".join(pipeline))
    logging.info("Source             : %s", source)
    logging.info("Destination        : %s", dest)
    if args.dry_run:
        logging.info("Mode               : DRY RUN (no files will be copied)")

    # Scan files
    audio_files = find_audio_files(source)
    if not audio_files:
        sys.exit("[INFO] No audio files found in source directory.")
    logging.info("Tracks found       : %d", len(audio_files))

    # Parallel tag read - all files at once
    logging.info("Reading tags       : scanning %d files across %d threads...",
                 len(audio_files), TAG_WORKERS)
    tag_results = read_all_tags(audio_files)
    logging.info("Tag scan complete.\n")

    stats: dict[str, int] = {}
    method_counts: dict[str, int] = {}
    errors: list[str] = []
    duplicate_count = 0
    rename_count = 0
    skipped_count = 0

    for i, track in enumerate(audio_files, 1):
        try:
            tag_data = tag_results[track]
            _, _, meta = tag_data
            title, artist = meta["title"], meta["artist"]

            genre, method = classify_track(track, offline=args.offline, tag_data=tag_data, use_brainz=args.brainz)
            dest_dir = dest / genre

            # Skip files already present at the correct size
            if not args.dry_run and already_copied(track, dest_dir):
                skipped_count += 1
                logging.debug("[%d/%d] SKIPPED (already exists)  %s", i, len(audio_files), track.name)
                stats[genre] = stats.get(genre, 0) + 1
                method_counts[method] = method_counts.get(method, 0) + 1
                continue

            copied_to, is_duplicate, renamed = safe_copy(track, dest_dir, dry_run=args.dry_run)

            stats[genre] = stats.get(genre, 0) + 1
            method_counts[method] = method_counts.get(method, 0) + 1
            if is_duplicate:
                duplicate_count += 1
            if renamed:
                rename_count += 1

            tags = []
            if renamed:
                tags.append(f"renamed: {track.name} -> {renamed}")
            if is_duplicate:
                tags.append("duplicate overwritten")
            tag_str = f"  [{', '.join(tags)}]" if tags else ""

            logging.info(
                "[%d/%d] %s  ->  %s/%s  (%s)%s",
                i, len(audio_files),
                track.name, genre, copied_to.name, method, tag_str,
            )
        except Exception as e:
            errors.append(f"{track.name}: {e}")
            logging.warning("SKIPPED %s - %s", track.name, e)

    # Save cache to disk
    cache_save()

    # Summary
    total = len(audio_files)
    unsorted_count = stats.get("Unsorted", 0)
    sorted_count = total - unsorted_count - len(errors)

    print("\n" + "=" * 62)
    print("  DJ Music Organizer - Summary")
    print("=" * 62)
    print(f"  Source      : {source}")
    print(f"  Destination : {dest}")
    print(f"  Total       : {total} tracks")
    print(f"  Sorted      : {sorted_count}  |  Unsorted: {unsorted_count}  |  "
          f"Renamed: {rename_count}  |  Dupes overwritten: {duplicate_count}  |  "
          f"Skipped (unchanged): {skipped_count}  |  Errors: {len(errors)}")

    print("\n  Genre breakdown:")
    for genre, count in sorted(stats.items(), key=lambda x: -x[1]):
        if genre.startswith("House/"):
            continue
        bar = "=" * min(count, 40)
        marker = " <- review these" if genre == "Unsorted" else ""
        print(f"    {genre:<30} {count:>4}  {bar}{marker}")
        if genre == "House":
            for sg, sc in sorted(
                ((g, c) for g, c in stats.items() if g.startswith("House/")),
                key=lambda x: -x[1],
            ):
                label = sg.replace("House/", "")
                sbar = "=" * min(sc, 34)
                print(f"      +-- {label:<26} {sc:>4}  {sbar}")

    print("\n  Detection methods:")
    for method, count in sorted(method_counts.items(), key=lambda x: -x[1]):
        print(f"    {method:<30} {count:>4} tracks")

    if errors:
        print("\n  Errors:")
        for e in errors:
            print(f"    x {e}")

    print("=" * 62)
    if args.dry_run:
        print("  DRY RUN complete - no files were copied.")
    else:
        print("  Done! Your DJ library is ready.")
        if unsorted_count:
            print(f"\n  Tip: {unsorted_count} track(s) landed in Unsorted/.")
            print("  Add their genre strings to DJ_GENRES in the script to catch them next time.")
    print()


if __name__ == "__main__":
    main()
