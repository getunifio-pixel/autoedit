"""Step 3: find and download images, b-roll clips and person pictures."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from common import AutoEditError, env_get, load_json, save_json

PEXELS_DEFAULT_BASE = "https://api.pexels.com"
PER_PAGE = 8
SCREEN_TYPES = ("image", "broll", "person")
PEOPLE_EXT = (".png", ".jpg", ".jpeg", ".webp")

PEOPLE_README = """Pictures of people go in this folder.

Best: a cutout, that is a PNG with a transparent background.
Name the file after the person, so autoedit uses it when the script says their name.
Examples:
  Elon Musk.png
  elon_musk.png
  Zbigniew Kowalczyk.png

If there is no file here for a name in your script, autoedit searches Pexels for a photo instead.
Files in this folder are never deleted or uploaded. They are only used in your videos.
"""


def _ensure_people_folder(project):
    folder = Path(project) / "people"
    folder.mkdir(parents=True, exist_ok=True)
    readme = folder / "README.txt"
    if not readme.exists():
        readme.write_text(PEOPLE_README, encoding="utf-8")
    return folder


def _norm_name(text):
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _find_local_person(project, name):
    """A picture or cutout in projects/<name>/people/ that matches the person's name."""
    folder = Path(project) / "people"
    want = _norm_name(name)
    if not folder.exists() or not want:
        return None
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.suffix.lower() in PEOPLE_EXT and _norm_name(f.stem) == want:
            return f
    return None


def _api_base():
    return env_get("PEXELS_API_BASE", PEXELS_DEFAULT_BASE).rstrip("/")


def _get_key():
    key = env_get("PEXELS_API_KEY")
    if (not key) or ("put-your-key" in key):
        raise AutoEditError(
            "Pexels is not set up yet: PEXELS_API_KEY is missing in .env.\n"
            "Open the file .env in the autoedit folder and paste your free key from "
            "https://www.pexels.com/api/new/\n"
            "Copy .env.example to .env if you have not made .env yet."
        )
    return key


def _pexels_get(path, params, key):
    url = _api_base() + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"Authorization": key, "User-Agent": "autoedit/1.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        if e.code in (401, 403):
            raise AutoEditError(
                f"Pexels refused your key (HTTP {e.code}).\n"
                "Check PEXELS_API_KEY in .env and make sure it is copied completely."
            )
        if e.code == 429:
            raise AutoEditError(
                "Pexels says you made too many requests (HTTP 429).\n"
                "Wait a minute and run the command again."
            )
        raise AutoEditError(f"Pexels returned an error (HTTP {e.code}).\nDetails: {detail}")
    except urllib.error.URLError as e:
        raise AutoEditError(
            "I cannot reach Pexels. Check your internet connection and try again.\n"
            f"Details: {e.reason}"
        )
    except Exception as e:
        raise AutoEditError(f"The Pexels search failed.\nDetails: {e}")


def _pick_photo(results):
    """Best landscape photo from the Pexels results, or None."""
    photos = results.get("photos") or []
    if not photos:
        return None

    def score(p):
        w = int(p.get("width") or 0)
        h = int(p.get("height") or 0)
        landscape = w >= h
        big_enough = w >= 1600
        return (0 if landscape and big_enough else 1 if landscape else 2, abs(w - 1920) if w else 9999)

    photos = sorted(photos, key=score)
    for p in photos:
        src = p.get("src") or {}
        url = src.get("large2x") or src.get("original") or src.get("large")
        if url:
            return {
                "url": url,
                "source_url": p.get("url") or "",
                "creator": p.get("photographer") or "Unknown",
                "title": (p.get("alt") or "").strip(),
            }
    return None


def _pick_video(results):
    """Best landscape mp4 file from the Pexels video results, or None."""
    for v in results.get("videos") or []:
        files = [f for f in (v.get("video_files") or []) if f.get("link")]
        mp4 = [f for f in files if (f.get("file_type") == "video/mp4") and f.get("width") and f.get("height")]
        if not mp4:
            mp4 = [f for f in files if (f.get("file_type") == "video/mp4") and f.get("width")]
        if not mp4:
            continue
        landscape = [f for f in mp4 if int(f.get("width") or 0) >= int(f.get("height") or 0)]
        if landscape:
            mp4 = landscape

        # Prefer the smallest file at 1920 wide or more; if only small files exist, take the biggest.
        def score(f):
            w = int(f.get("width") or 0)
            return (0 if w >= 1920 else 1, abs(w - 1920) if w else 9999)

        best = sorted(mp4, key=score)[0]
        user = v.get("user") or {}
        return {
            "url": best["link"],
            "source_url": v.get("url") or "",
            "creator": user.get("name") or "Unknown",
            "title": "",
        }
    return None


def _download(url, dest):
    """Download url to dest. Raises AutoEditError with a plain reason on failure."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 autoedit/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp, Path(dest).open("wb") as f:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
    except Exception as e:
        try:
            Path(dest).unlink(missing_ok=True)
        except OSError:
            pass
        raise AutoEditError(str(e))
    if not Path(dest).exists() or Path(dest).stat().st_size < 1000:
        Path(dest).unlink(missing_ok=True)
        raise AutoEditError("the downloaded file was empty")


def _fetch_entry_to_asset(entry, project, position, key):
    """Fetch (or find) the asset for one image, broll or person entry.

    Returns (asset_relative_path, credit_dict_or_None, error_reason).
    credit is None when a local picture from people/ is used.
    Hard API errors (bad key, no internet) raise AutoEditError.
    """
    typ = entry["type"]
    query = entry.get("query") or entry.get("name") or ""
    if typ == "person":
        local = _find_local_person(project, entry.get("name") or query)
        if local is not None:
            return f"people/{local.name}", None, None

    if typ in ("image", "person"):
        results = _pexels_get("/v1/search", {"query": query, "per_page": PER_PAGE, "orientation": "landscape"}, key)
        found = _pick_photo(results)
        ext = ".jpg"
    else:
        results = _pexels_get("/videos/search", {"query": query, "per_page": PER_PAGE, "orientation": "landscape"}, key)
        found = _pick_video(results)
        ext = ".mp4"
    if not found:
        if typ == "person":
            return None, None, "no picture in the people folder and Pexels found nothing"
        return None, None, "Pexels found nothing for this search"

    assets_dir = Path(project) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    filename = f"shot_{position:02d}_{typ}{ext}"
    dest = assets_dir / filename
    try:
        _download(found["url"], dest)
    except AutoEditError as e:
        return None, None, f"download failed ({e})"

    credit = {
        "position": position,
        "type": typ,
        "query": query,
        "creator": found["creator"],
        "source_url": found["source_url"],
        "file": f"assets/{filename}",
    }
    return f"assets/{filename}", credit, None


def _credit_text(c):
    return (
        f"{c['position']}. {c['type']}  \"{c['query']}\"\n"
        f"   Creator: {c['creator']}\n"
        f"   Source:  {c['source_url']}\n"
        f"   File:    {c['file']}\n\n"
    )


def _append_credit(project, credit):
    path = Path(project) / "credits.txt"
    new = not path.exists()
    with path.open("a", encoding="utf-8") as f:
        if new:
            f.write("Visual credits\n")
            f.write("Photos and video clips come from Pexels (https://www.pexels.com).\n")
            f.write("The Pexels license allows free use; see https://www.pexels.com/license/\n\n")
        f.write(_credit_text(credit))


def fetch_all(project, log, reset=True):
    """Download assets for every image, broll and person entry in shotlist.json."""
    project = Path(project)
    shotlist_path = project / "shotlist.json"
    shots = load_json(shotlist_path)
    if not isinstance(shots, list):
        raise AutoEditError(
            "shotlist.json must be a simple list of visuals, like [ {...}, {...} ].\n"
            "Fix the file or run autoedit plan again."
        )

    log.step("Fetching assets")
    key = _get_key()
    _ensure_people_folder(project)
    assets_dir = project / "assets"
    if reset and assets_dir.exists():
        for child in assets_dir.iterdir():
            if child.is_file():
                child.unlink()
    assets_dir.mkdir(exist_ok=True)
    credits_path = project / "credits.txt"
    if reset and credits_path.exists():
        credits_path.unlink()

    downloaded = skipped = local_count = 0
    for position, entry in enumerate(shots, 1):
        if not isinstance(entry, dict) or entry.get("type") not in SCREEN_TYPES:
            continue
        typ = entry["type"]
        query = str(entry.get("query", ""))
        name = entry.get("name")
        label = f"shot {position} ({typ} at {float(entry.get('start', 0)):.1f}s, query '{query}')"
        asset, credit, error = _fetch_entry_to_asset(entry, project, position, key)
        if error:
            entry.pop("asset", None)
            skipped += 1
            log.line(f"SKIPPED {label}: {error}.")
            continue
        entry["asset"] = asset
        if credit is None:
            local_count += 1
            log.line(f"FOUND local picture for person '{name}': {asset}")
            continue
        _append_credit(project, credit)
        downloaded += 1
        log.line(f"DOWNLOADED {label} -> {asset} (by {credit['creator']})")

    save_json(shotlist_path, shots)
    log.line(f"Assets: {downloaded} downloaded, {local_count} local picture(s), {skipped} skipped. "
             f"Credits: {credits_path.name}")
    log.line(f"Your own people cutouts go in: {project / 'people'} "
             "(PNG with transparent background, named after the person).")


def ensure_assets_for_render(project, shots, log, only_positions=None):
    """Before rendering: fetch or find any image/broll/person entry that has no asset file yet.

    Never stops the work because of one failed download: the entry is skipped and logged.
    Returns the set of positions (1-based) that have a usable asset.
    """
    project = Path(project)
    _ensure_people_folder(project)
    usable = set()
    missing = []
    for position, entry in enumerate(shots, 1):
        if not isinstance(entry, dict) or entry.get("type") not in SCREEN_TYPES:
            continue
        if only_positions is not None and position not in only_positions:
            continue
        asset = entry.get("asset")
        if asset and (project / asset).exists() and (project / asset).stat().st_size > 1000:
            usable.add(position)
        else:
            missing.append(position)
    if not missing:
        return usable

    try:
        key = _get_key()
    except AutoEditError as e:
        log.line("Cannot download missing assets: " + str(e).splitlines()[0])
        # A person entry may still have a local cutout even when Pexels is not set up.
        for position in list(missing):
            entry = shots[position - 1]
            if entry.get("type") == "person":
                local = _find_local_person(project, entry.get("name") or entry.get("query"))
                if local is not None:
                    entry["asset"] = f"people/{local.name}"
                    usable.add(position)
                    missing.remove(position)
                    log.line(f"FOUND local picture for person '{entry.get('name')}': {entry['asset']}")
        if missing:
            save_json(project / "shotlist.json", shots)
        return usable

    for position in missing:
        entry = shots[position - 1]
        label = f"shot {position} ({entry['type']} at {float(entry.get('start', 0)):.1f}s, query '{entry.get('query')}')"
        try:
            asset, credit, error = _fetch_entry_to_asset(entry, project, position, key)
        except AutoEditError as e:
            log.line(f"SKIPPED {label}: {str(e).splitlines()[0]}")
            continue
        if error:
            log.line(f"SKIPPED {label}: {error}.")
            continue
        entry["asset"] = asset
        usable.add(position)
        if credit is None:
            log.line(f"FOUND local picture for person '{entry.get('name')}': {asset}")
        else:
            _append_credit(project, credit)
            log.line(f"DOWNLOADED missing asset for {label} -> {asset} (by {credit['creator']})")
    save_json(project / "shotlist.json", shots)
    return usable
