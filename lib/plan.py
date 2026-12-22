"""Step 2: ask an AI model to plan visuals and write shotlist.json."""

import json
import urllib.error
import urllib.request

from common import (
    AutoEditError,
    RunLog,
    env_get,
    load_env,
    load_json,
    save_json,
    project_dir,
    set_current,
)

MIN_CLEAN_START = 5.0      # the first 5 seconds stay clean
CAPTION_SECONDS = 2.5      # a date caption is on screen this long
MIN_SHOT = 3.0             # an image, b-roll clip or person picture lasts 3 to 6 seconds
MAX_SHOT = 6.0
ALLOWED_TYPES = ("image", "broll", "person", "date_caption")
SCREEN_TYPES = ("image", "broll", "person")

SYSTEM_PROMPT = """You plan the basic visuals for a narrated video about a real story.
You get the narration as timed lines (in seconds). Keep it simple and useful. Do the basics, no more:
dates, places, people, and a clear picture for what is being said.

Return ONLY JSON, no other text, in this shape:
{"shots": [
  {"start": 6.2, "end": 10.0, "type": "image", "query": "coal mining town 1980s", "reason": "short reason"},
  {"start": 10.0, "end": 13.0, "type": "broll", "query": "Houston Texas skyline", "reason": "short reason"},
  {"start": 13.0, "end": 15.5, "type": "date_caption", "caption": "March 14, 1989", "reason": "short reason"},
  {"start": 16.0, "end": 20.0, "type": "person", "name": "Elon Musk", "query": "Elon Musk portrait", "reason": "short reason"}
]}

The four types:
- "date_caption": a short on-screen caption. Add one EVERY time the speaker says a specific date, a year, or a place (a city, country, region or named landmark).
  "caption" is the date, year or place exactly as said, short and clean (for example "March 14, 1989", "Krakow, Poland", "2001"). It lasts about 2.5 seconds.
- "broll": a short video clip from a stock library. Use it when the speaker says a place, especially lines like "Welcome to Houston" or "we moved to Warsaw":
  add a broll of that place at that moment, with "query" naming the place (for example "Houston Texas skyline" or "Krakow old town Poland").
  Also use broll for an action that moves (a machine running, a city street, a train).
- "image": a still photo for a concrete thing in the words (an object, a place, a job, a time period). "query" is 2 to 5 plain English words that describe what is seen, for a stock photo search.
- "person": when the speaker says a person's name (first and last name, or a well-known single name), add a person picture at that moment.
  "name" is the person's name as said (for example "Zbigniew Kowalczyk"). "query" is a stock photo search for a picture of that person, for example "Zbigniew Kowalczyk portrait".

Rules you MUST follow:
- Do only these basics. Do NOT plan product shots, sales or ad visuals, sponsored content, logos, or abstract metaphors.
- Add an image or broll roughly every 6 to 10 seconds where the words describe something you can show.
- Add a date_caption at every date, year or place that is said. It is an overlay, so it MAY overlap an image or broll at the same time (it appears on top, lower left).
- Screen visuals (image, broll, person) must NEVER overlap each other. Keep them in time order.
- Each image, broll or person lasts 3 to 6 seconds (end minus start). A date_caption lasts about 2.5 seconds.
- Leave the first 5 seconds empty: every start must be 5.0 or later.
- Every time is inside the recording: start and end between 0 and the recording duration.
- Match each visual to what is said at that time. Use start times from the timed lines.
- Every entry needs "reason": one short line saying why this visual fits there.
"""


def _build_user_prompt(transcript):
    lines = []
    for seg in transcript.get("segments", []):
        lines.append(f"[{float(seg['start']):.2f}] {seg['text']}")
    if not lines:
        lines.append(f"[0.00] {transcript.get('text', '')}")
    return (
        f"Recording length: {transcript.get('duration', 0)} seconds.\n\n"
        "Transcript with start times in seconds:\n" + "\n".join(lines)
    )


def _ai_settings():
    load_env()
    base = env_get("AI_BASE_URL")
    model = env_get("AI_MODEL")
    key = env_get("AI_API_KEY")
    placeholder = lambda v: (not v) or ("put-your-key" in v)
    missing = [n for n, v in (("AI_BASE_URL", base), ("AI_MODEL", model), ("AI_API_KEY", key)) if placeholder(v)]
    if missing:
        raise AutoEditError(
            "Your AI settings are not complete.\n"
            "Open the file .env in the autoedit folder and fill in: " + ", ".join(missing) + "\n"
            "Copy .env.example to .env if you have not made .env yet.\n"
            "See the README section 'Set up your keys'."
        )
    return base, model, key


def _call_ai(messages):
    base, model, key = _ai_settings()
    url = base.rstrip("/") + "/chat/completions"
    payload = {"model": model, "messages": messages, "temperature": 0.3}

    last_error = None
    for first_try in (True, False):
        body = dict(payload)
        if first_try:
            # Ask for pure JSON when the provider supports it. Some do not: then retry without.
            body["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            if e.code == 400 and first_try:
                continue  # response_format not supported by this provider: try again without it
            if e.code in (401, 403):
                raise AutoEditError(
                    f"The AI service refused your key (HTTP {e.code}).\n"
                    "Check AI_API_KEY in .env. Make sure the key belongs to the service at AI_BASE_URL."
                )
            if e.code == 404:
                raise AutoEditError(
                    "The AI service says the address or the model is wrong (HTTP 404).\n"
                    "Check AI_BASE_URL (it usually ends with /v1) and AI_MODEL in .env.\n"
                    f"Details: {detail}"
                )
            if e.code == 429:
                raise AutoEditError(
                    "The AI service is busy or your limit is reached (HTTP 429).\n"
                    "Wait a minute and try again, or check your plan's limit."
                )
            raise AutoEditError(f"The AI service returned an error (HTTP {e.code}).\nDetails: {detail}")
        except urllib.error.URLError as e:
            raise AutoEditError(
                f"I cannot reach the AI service at {base}.\n"
                "Check your internet connection and AI_BASE_URL in .env.\n"
                f"Details: {e.reason}"
            )
        except Exception as e:
            raise AutoEditError(f"The AI service call failed.\nDetails: {e}")

        try:
            reply = json.loads(raw)
            content = reply["choices"][0]["message"]["content"]
        except Exception:
            raise AutoEditError(
                "The AI service sent an answer I do not understand (not the usual chat format).\n"
                "Check AI_BASE_URL and AI_MODEL in .env."
            )
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        last_error = content
        return str(content)
    raise AutoEditError(f"The AI service refused the request.\nDetails: {last_error}")


def _extract_entries(content):
    """Find the JSON list of shots in the model's answer."""
    text = (content or "").strip()
    if text.startswith("```"):
        # remove ```json ... ``` fences
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    decoder = json.JSONDecoder()
    candidates = [text]
    for ch in ("[", "{"):
        pos = text.find(ch)
        if pos > 0:
            candidates.append(text[pos:])
    data = None
    for cand in candidates:
        try:
            data = json.loads(cand)
            break
        except json.JSONDecodeError:
            data = None
            for i, c in enumerate(cand):
                if c in "[{":
                    try:
                        data, _ = decoder.raw_decode(cand[i:])
                        break
                    except json.JSONDecodeError:
                        continue
            if data is not None:
                break
    if data is None:
        raise AutoEditError(
            "The AI model did not send back a plan I can read (no JSON found).\n"
            "Run the command again. If it keeps happening, try a stronger AI_MODEL in .env."
        )
    if isinstance(data, dict):
        for key in ("shots", "entries", "visuals", "items", "plan"):
            if isinstance(data.get(key), list):
                return data[key]
        lists = [v for v in data.values() if isinstance(v, list)]
        if len(lists) == 1:
            return lists[0]
        raise AutoEditError("The AI model sent JSON, but it has no list of shots.")
    if isinstance(data, list):
        return data
    raise AutoEditError("The AI model sent JSON, but it is not a list of shots.")


def _spoken_text(transcript, start, end):
    words = [
        w.get("word", "")
        for w in transcript.get("words", [])
        if float(w.get("end", 0)) > start and float(w.get("start", 1e9)) < end
    ]
    return " ".join(words).strip(" ,.!?;:-")


def _item_label(entry):
    if entry["type"] == "date_caption":
        return f"date_caption '{entry['caption']}'"
    if entry["type"] == "person":
        return f"person '{entry['name']}'"
    return f"{entry['type']} '{entry['query']}'"


def normalize_entries(raw_entries, duration, transcript, log):
    """Clean the AI's plan and enforce the rules. Returns the shot list."""
    end_limit = float(duration or transcript.get("duration") or 0)
    items = []
    for n, e in enumerate(raw_entries, 1):
        if not isinstance(e, dict):
            log.line(f"SKIPPED entry {n}: it is not an object with start, end, type.")
            continue
        typ = str(e.get("type", "")).strip().lower().replace("-", "_").replace(" ", "_")
        if typ == "b_roll":
            typ = "broll"
        if typ == "date":
            typ = "date_caption"
        if typ == "cutout":
            typ = "person"
        if typ not in ALLOWED_TYPES:
            log.line(f"SKIPPED entry {n}: unknown type '{e.get('type')}' "
                     "(use image, broll, person or date_caption).")
            continue
        try:
            start = float(e.get("start"))
            end = float(e.get("end", start))
        except (TypeError, ValueError):
            log.line(f"SKIPPED entry {n}: start or end time is not a number.")
            continue
        reason = str(e.get("reason", "")).strip()
        if typ == "date_caption":
            caption = str(e.get("caption") or "").strip()
            if not caption:
                caption = _spoken_text(transcript, max(0.0, start), start + 3.0)
            if not caption:
                log.line(f"SKIPPED date_caption at {start:.1f}s: it has no caption text.")
                continue
            entry = {
                "start": round(max(start, MIN_CLEAN_START), 2),
                "type": "date_caption",
                "caption": caption,
                "reason": reason,
            }
            entry["end"] = round(entry["start"] + CAPTION_SECONDS, 2)
        elif typ == "person":
            name = str(e.get("name") or e.get("person") or "").strip()
            query = str(e.get("query") or e.get("search_query") or "").strip()
            if not name:
                name = query
            if not name:
                log.line(f"SKIPPED person at {start:.1f}s: it has no name.")
                continue
            if not query:
                query = f"{name} portrait"
            if not (end > start):
                log.line(f"SKIPPED person '{name}' at {start:.1f}s: end time is not after start time.")
                continue
            entry = {
                "start": round(start, 2),
                "end": round(end, 2),
                "type": "person",
                "name": name,
                "query": query,
                "reason": reason,
            }
        else:
            query = str(e.get("query") or e.get("search_query") or "").strip()
            if not query:
                log.line(f"SKIPPED {typ} at {start:.1f}s: it has no search query.")
                continue
            if not (end > start):
                log.line(f"SKIPPED {typ} at {start:.1f}s: end time is not after start time.")
                continue
            entry = {
                "start": round(start, 2),
                "end": round(end, 2),
                "type": typ,
                "query": query,
                "reason": reason,
            }
        items.append(entry)

    items.sort(key=lambda x: (x["start"], x["end"]))
    placed = []
    last_screen_end = 0.0
    last_caption_end = 0.0
    for entry in items:
        typ = entry["type"]
        what = entry.get("caption") if typ == "date_caption" else (entry.get("name") or entry.get("query"))

        # Keep the first 5 seconds clean.
        if entry["start"] < MIN_CLEAN_START:
            log.line(f"ADJUSTED {typ} '{what}': moved from {entry['start']:.1f}s to {MIN_CLEAN_START:.1f}s "
                     "(first 5 seconds stay clean).")
            if typ == "date_caption":
                entry["start"] = MIN_CLEAN_START
                entry["end"] = round(MIN_CLEAN_START + CAPTION_SECONDS, 2)
            else:
                length = max(entry["end"] - entry["start"], MIN_SHOT)
                entry["start"] = MIN_CLEAN_START
                entry["end"] = round(MIN_CLEAN_START + length, 2)

        # Stay inside the recording.
        if end_limit and entry["start"] >= end_limit - 0.5:
            log.line(f"SKIPPED {typ} '{what}': it starts after the recording ends ({end_limit:.1f}s).")
            continue
        if end_limit and entry["end"] > end_limit:
            entry["end"] = round(end_limit, 2)
            if entry["end"] - entry["start"] < 1.0:
                log.line(f"SKIPPED {typ} '{what}': too close to the end of the recording.")
                continue
            log.line(f"ADJUSTED {typ} '{what}': shortened to end with the recording at {end_limit:.1f}s.")

        # Images, b-roll clips and person pictures last 3 to 6 seconds.
        if typ != "date_caption":
            length = entry["end"] - entry["start"]
            if length > MAX_SHOT:
                entry["end"] = round(entry["start"] + MAX_SHOT, 2)
                log.line(f"ADJUSTED {typ} '{what}': shortened from {length:.1f}s to {MAX_SHOT:.1f}s.")
            elif length < MIN_SHOT and (not end_limit or entry["start"] + MIN_SHOT <= end_limit):
                entry["end"] = round(entry["start"] + MIN_SHOT, 2)
                log.line(f"ADJUSTED {typ} '{what}': lengthened from {length:.1f}s to {MIN_SHOT:.1f}s.")

        # Screen visuals never overlap each other. Captions are overlays and may sit over a visual.
        if typ == "date_caption":
            if entry["start"] < last_caption_end - 0.001:
                log.line(f"SKIPPED {typ} '{what}' at {entry['start']:.1f}s: it overlaps the caption before it "
                         f"(which ends at {last_caption_end:.1f}s).")
                continue
            last_caption_end = entry["end"]
        else:
            if entry["start"] < last_screen_end - 0.001:
                log.line(f"SKIPPED {typ} '{what}' at {entry['start']:.1f}s: it overlaps the visual before it "
                         f"(which ends at {last_screen_end:.1f}s).")
                continue
            last_screen_end = entry["end"]
        placed.append(entry)

    placed.sort(key=lambda x: (x["start"], x["end"]))
    for entry in placed:
        if entry["type"] == "date_caption":
            log.line(f"PLACED date_caption {entry['start']:.2f}s-{entry['end']:.2f}s "
                     f"caption='{entry['caption']}' reason='{entry['reason']}'")
        elif entry["type"] == "person":
            log.line(f"PLACED person {entry['start']:.2f}s-{entry['end']:.2f}s name='{entry['name']}' "
                     f"query='{entry['query']}' reason='{entry['reason']}'")
        else:
            log.line(f"PLACED {entry['type']} {entry['start']:.2f}s-{entry['end']:.2f}s "
                     f"query='{entry['query']}' reason='{entry['reason']}'")
    return placed


def make_plan(transcript, log):
    """Ask the AI model and return the cleaned shot list."""
    base, model, _ = _ai_settings()
    log.line(f"Asking the AI model '{model}' at {base} for a visual plan (this can take up to a minute)...")
    content = _call_ai([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(transcript)},
    ])
    raw = _extract_entries(content)
    log.line(f"The AI model sent {len(raw)} entr{'y' if len(raw) == 1 else 'ies'}. "
             "Checking them against your rules...")
    return normalize_entries(raw, transcript.get("duration"), transcript, log)


def run_plan_command(recording_text, script_text=None, fresh=False):
    from transcribe import run_transcribe_command
    from fetch import fetch_all

    transcript_path = run_transcribe_command(recording_text, script_text, fresh)
    project = transcript_path.parent
    set_current(project)
    log = RunLog(project)
    transcript = load_json(transcript_path)

    log.step("Planning")
    shotlist_path = project / "shotlist.json"
    if shotlist_path.exists():
        log.line("Replacing the old shotlist.json with a new plan.")
    shots = make_plan(transcript, log)
    save_json(shotlist_path, shots)
    log.line(f"Saved {len(shots)} visual(s) to {shotlist_path}")
    log.line("You can edit this file: change or delete entries, save it, then run: autoedit render")
    log.line("For a Final Cut Pro project to keep editing: autoedit fcp")

    fetch_all(project, log, reset=True)
