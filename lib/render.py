"""Step 4: build the final 1920x1080 mp4 with FFmpeg from shotlist.json."""

import json
from pathlib import Path

from common import (
    AutoEditError,
    RunLog,
    VIDEO_EXT,
    env_get,
    find_program,
    get_current,
    load_json,
    media_duration,
    run_command,
)

WIDTH, HEIGHT, FPS = 1920, 1080, 30
CAPTION_SECONDS = 2.5
CAPTION_FADE = 0.4
PREVIEW_SECONDS = 60.0
BG_COLOR = "0x101418"
ALLOWED_TYPES = ("image", "broll", "person", "date_caption")
SCREEN_TYPES = ("image", "broll", "person")

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _find_font():
    override = env_get("FONT_PATH")
    if override:
        if Path(override).exists():
            return override
        raise AutoEditError(
            f"The font path in your .env (FONT_PATH={override}) does not exist. Fix it or remove that line."
        )
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return p
    raise AutoEditError(
        "I cannot find a font to draw the date captions.\n"
        "Set FONT_PATH in .env to the full path of a .ttf font file (for example an Arial font)."
    )


def _probe_streams(recording):
    """Return {'audio': codec or None, 'video': True/False}, or None if ffprobe fails."""
    try:
        ffprobe = find_program("ffprobe", "FFPROBE_PATH")
    except AutoEditError:
        return None
    ok, out, _ = run_command(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "json", str(recording)],
        "ffprobe",
    )
    if not ok:
        return None
    try:
        streams = json.loads(out).get("streams", [])
    except Exception:
        return None
    audio = next((s.get("codec_name") for s in streams if s.get("codec_type") == "audio"), None)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    video = any(s.get("codec_type") == "video" for s in streams)
    return {"audio": audio if has_audio else None, "video": video}


def _has_alpha(path):
    """True when the picture is a PNG/WebP cutout with transparency."""
    try:
        ffprobe = find_program("ffprobe", "FFPROBE_PATH")
    except AutoEditError:
        return False
    ok, out, _ = run_command(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt",
         "-of", "default=nw=1:nk=1", str(path)],
        "ffprobe",
    )
    if not ok:
        return False
    pf = out.strip().lower()
    return any(mark in pf for mark in ("rgba", "bgra", "argb", "abgr", "yuva", "ya8", "ya16", "gbrap", "pal8"))


def _what(entry):
    if entry["type"] == "date_caption":
        return entry.get("caption")
    if entry["type"] == "person":
        return entry.get("name") or entry.get("query")
    return entry.get("query")


def _usable_shots(shots, limit, log, window_name):
    """Check the user's shot list and return the entries that can be rendered, in time order."""
    items = []
    for pos, e in enumerate(shots, 1):
        if not isinstance(e, dict):
            log.line(f"SKIPPED entry {pos}: it is not an object with start, end and type.")
            continue
        typ = str(e.get("type", "")).strip().lower().replace("-", "_").replace(" ", "_")
        if typ == "b_roll":
            typ = "broll"
        if typ == "date":
            typ = "date_caption"
        if typ == "cutout":
            typ = "person"
        if typ not in ALLOWED_TYPES:
            log.line(f"SKIPPED entry {pos}: unknown type '{e.get('type')}' "
                     "(use image, broll, person or date_caption).")
            continue
        try:
            start = float(e.get("start"))
            end = float(e.get("end", start))
        except (TypeError, ValueError):
            log.line(f"SKIPPED entry {pos}: start or end time is not a number.")
            continue
        reason = str(e.get("reason", "")).strip()
        if typ == "date_caption":
            caption = str(e.get("caption") or "").strip()
            if not caption:
                log.line(f"SKIPPED date_caption at {start:.1f}s: it has no caption text.")
                continue
            item = {"pos": pos, "start": round(start, 2), "end": round(start + CAPTION_SECONDS, 2),
                    "type": typ, "caption": caption, "reason": reason}
        elif typ == "person":
            name = str(e.get("name") or e.get("person") or e.get("query") or "").strip()
            query = str(e.get("query") or "").strip() or f"{name} portrait"
            if not name:
                log.line(f"SKIPPED person at {start:.1f}s: it has no name.")
                continue
            if not (end > start):
                log.line(f"SKIPPED person '{name}' at {start:.1f}s: end time is not after start time.")
                continue
            item = {"pos": pos, "start": round(start, 2), "end": round(end, 2),
                    "type": typ, "name": name, "query": query, "reason": reason}
        else:
            query = str(e.get("query") or "").strip()
            if not query:
                log.line(f"SKIPPED entry {pos} ({typ} at {start:.1f}s): it has no search query.")
                continue
            if not (end > start):
                log.line(f"SKIPPED {typ} at {start:.1f}s, query '{query}': end time is not after start time.")
                continue
            item = {"pos": pos, "start": round(start, 2), "end": round(end, 2),
                    "type": typ, "query": query, "reason": reason}
        items.append(item)

    items.sort(key=lambda x: (x["start"], x["end"]))
    kept = []
    last_screen_end = 0.0
    last_caption_end = 0.0
    for item in items:
        typ = item["type"]
        what = _what(item)
        if item["start"] < 0:
            log.line(f"SKIPPED {typ} '{what}': it starts before the recording begins.")
            continue
        if item["start"] >= limit - 0.2:
            extra = "the 60-second preview" if window_name else "the recording"
            log.line(f"SKIPPED {typ} '{what}': it starts after the end of {extra} ({limit:.1f}s).")
            continue
        if item["end"] > limit:
            item["end"] = round(limit, 2)
            if item["end"] - item["start"] < 0.3:
                log.line(f"SKIPPED {typ} '{what}': too close to the end ({limit:.1f}s).")
                continue
            log.line(f"ADJUSTED {typ} '{what}': shortened to end at {limit:.1f}s.")
        # Screen visuals never overlap each other. Date captions are overlays and may sit on top.
        if typ == "date_caption":
            if item["start"] < last_caption_end - 0.001:
                log.line(f"SKIPPED {typ} '{what}' at {item['start']:.1f}s: it overlaps the caption before it "
                         f"(which ends at {last_caption_end:.1f}s).")
                continue
            last_caption_end = item["end"]
        else:
            if item["start"] < last_screen_end - 0.001:
                log.line(f"SKIPPED {typ} '{what}' at {item['start']:.1f}s: it overlaps the visual before it "
                         f"(which ends at {last_screen_end:.1f}s).")
                continue
            last_screen_end = item["end"]
        kept.append(item)
    kept.sort(key=lambda x: (x["start"], x["end"]))
    return kept


def _build_filter_script(final_entries, input_index, has_video, audio_only, out_dur, font, project, tmp):
    """Build the FFmpeg filter graph. Returns (text, final_label)."""
    lines = []
    dur_s = f"{out_dur:.3f}"

    # The base layer: the speaker's video, or a plain dark background for audio-only recordings.
    if has_video:
        lines.append(
            f"[0:v]fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
            f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color={BG_COLOR},setsar=1,format=yuv420p,"
            f"tpad=stop_mode=clone:stop_duration=2,trim=duration={dur_s},setpts=PTS-STARTPTS[base]"
        )
    else:
        lines.append(
            f"[0:v]fps={FPS},setsar=1,format=yuv420p,trim=duration={dur_s},setpts=PTS-STARTPTS[base]"
        )
    current = "base"

    # Visuals: full-screen photos and clips, and cutouts of people over the speaker.
    k = 0
    for e in final_entries:
        if e["type"] == "date_caption":
            continue
        k += 1
        idx = input_index[e["pos"]]
        d = e["end"] - e["start"]
        dur = f"{d:.3f}"
        shift = f"setpts=PTS-STARTPTS+{e['start']:.3f}/TB"
        if e["type"] == "person" and e.get("cutout"):
            # A cutout (transparent PNG) stands in the lower right corner, over you.
            chain = (
                f"[{idx}:v]scale=900:640:force_original_aspect_ratio=decrease,fps={FPS},"
                f"format=rgba,trim=duration={dur},{shift}[vis{k}]"
            )
            lines.append(chain)
            out = f"v{k}"
            lines.append(
                f"[{current}][vis{k}]overlay=x=W-w-100:y=H-h:format=auto:"
                f"enable='between(t,{e['start']:.3f},{e['end']:.3f})':eof_action=pass[{out}]"
            )
            current = out
            continue
        if e["type"] in ("image", "person") and audio_only:
            # Slow zoom for still pictures over an audio-only recording.
            chain = (
                f"[{idx}:v]scale={WIDTH * 2}:{HEIGHT * 2}:force_original_aspect_ratio=increase,"
                f"crop={WIDTH * 2}:{HEIGHT * 2},fps={FPS},setsar=1,format=yuv420p,"
                f"zoompan=z='min(1+0.0006*on,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},trim=duration={dur},{shift}[vis{k}]"
            )
        else:
            chain = (
                f"[{idx}:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1,format=yuv420p,"
                f"trim=duration={dur},{shift}[vis{k}]"
            )
        lines.append(chain)
        out = f"v{k}"
        lines.append(
            f"[{current}][vis{k}]overlay=0:0:enable='between(t,{e['start']:.3f},{e['end']:.3f})'"
            f":eof_action=pass[{out}]"
        )
        current = out

    # Date captions: white text, lower left, 2.5 seconds, short fade in and out.
    font_esc = _filter_path(font)
    for n, e in enumerate(final_entries, 1):
        if e["type"] != "date_caption":
            continue
        caption_file = tmp / f"caption_{e['pos']}.txt"
        caption_file.write_text(e["caption"], encoding="utf-8")
        S, E = e["start"], e["end"]
        fade = min(CAPTION_FADE, (E - S) / 4.0)
        alpha = (
            f"if(lt(t,{S:.3f}+{fade:.2f}),(t-{S:.3f})/{fade:.2f},"
            f"if(lt(t,{E:.3f}-{fade:.2f}),1,max(0,({E:.3f}-t)/{fade:.2f})))"
        )
        out = f"vcap{n}"
        lines.append(
            f"[{current}]drawtext=fontfile='{font_esc}':textfile='tmp/caption_{e['pos']}.txt'"
            f":expansion=none:fontsize=54:fontcolor=white:shadowcolor=black@0.55:shadowx=2:shadowy=2"
            f":x=96:y=h-170:alpha='{alpha}':enable='between(t,{S:.3f},{E:.3f})'[{out}]"
        )
        current = out

    # FFmpeg needs the whole graph as one line, with filters separated by semicolons.
    return ";".join(lines), current


def _filter_path(path):
    """Escape a path for use inside an FFmpeg filter option."""
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def run_render_command(preview=False):
    project = get_current()
    log = RunLog(project)
    shotlist_path = project / "shotlist.json"
    transcript_path = project / "transcript.json"
    shots = load_json(shotlist_path)
    transcript = load_json(transcript_path)
    if not isinstance(shots, list):
        raise AutoEditError(
            "shotlist.json must be a simple list of visuals, like [ {...}, {...} ].\n"
            "Fix the file or run autoedit plan again."
        )
    recording = Path(transcript.get("recording", "")).expanduser()
    if not recording.exists():
        raise AutoEditError(
            f"I cannot find your recording: {recording}\n"
            "It was moved or renamed after planning. Put it back, or run autoedit plan again."
        )

    log.step("Preview (first 60 seconds)" if preview else "Render")
    duration = media_duration(recording) or float(transcript.get("duration") or 0)
    if not duration or duration <= 0:
        raise AutoEditError("I cannot read the length of the recording. Check that it plays, then try again.")
    limit = min(duration, PREVIEW_SECONDS) if preview else duration
    out_name = "preview.mp4" if preview else "final.mp4"
    out_path = project / out_name

    # 1. Check the shot list (the user may have edited it by hand).
    candidates = _usable_shots(shots, limit, log, window_name=preview)
    need = {e["pos"] for e in candidates if e["type"] in SCREEN_TYPES}

    # 2. Make sure every screen entry has its asset file; fetch missing ones now.
    from fetch import ensure_assets_for_render
    usable_assets = ensure_assets_for_render(project, shots, log, only_positions=need)

    final_entries = []
    for e in candidates:
        if e["type"] in SCREEN_TYPES:
            asset = shots[e["pos"] - 1].get("asset")
            if e["pos"] not in usable_assets or not asset or not (project / asset).exists():
                what = _what(e)
                log.line(f"SKIPPED {e['type']} '{what}' at {e['start']:.1f}s: it has no asset file "
                         "(the download was skipped or failed).")
                continue
            e["asset"] = asset
            if e["type"] == "person":
                e["cutout"] = _has_alpha(project / asset)
        final_entries.append(e)

    for e in final_entries:
        if e["type"] == "date_caption":
            log.line(f"PLACED date_caption {e['start']:.2f}s-{e['end']:.2f}s caption='{e['caption']}'")
        elif e["type"] == "person":
            kind = "cutout" if e.get("cutout") else "picture"
            log.line(f"PLACED person {e['start']:.2f}s-{e['end']:.2f}s name='{e['name']}' "
                     f"({kind}) file={e['asset']}")
        else:
            log.line(f"PLACED {e['type']} {e['start']:.2f}s-{e['end']:.2f}s query='{e['query']}' file={e['asset']}")

    # 3. Read the recording's streams.
    probed = _probe_streams(recording)
    if probed is not None:
        has_video = probed["video"]
        audio_codec = probed["audio"]
    else:
        has_video = recording.suffix.lower() in VIDEO_EXT
        audio_codec = None
    if probed is not None and audio_codec is None:
        raise AutoEditError(f"The recording has no sound: {recording.name}. Check the file, then try again.")
    audio_only_recording = not has_video

    ffmpeg = find_program("ffmpeg", "FFMPEG_PATH")
    font = _find_font()

    tmp = project / "tmp"
    tmp.mkdir(exist_ok=True)
    # Remove old caption text files so none are left over from an earlier plan.
    for old in tmp.glob("caption_*.txt"):
        old.unlink(missing_ok=True)

    # 4. Build the FFmpeg inputs.
    inputs = []
    if has_video:
        inputs += ["-i", str(recording)]
        audio_input = 0
        next_idx = 1
    else:
        inputs += ["-f", "lavfi", "-i", f"color=c={BG_COLOR}:s={WIDTH}x{HEIGHT}:r={FPS}:d={limit:.3f}"]
        inputs += ["-i", str(recording)]
        audio_input = 1
        next_idx = 2

    input_index = {}
    for e in final_entries:
        if e["type"] == "date_caption":
            continue
        d = e["end"] - e["start"]
        if e["type"] == "broll":
            inputs += ["-stream_loop", "-1", "-t", f"{d:.3f}", "-i", e["asset"]]
        else:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d:.3f}", "-i", e["asset"]]
        input_index[e["pos"]] = next_idx
        next_idx += 1

    # 5. Build the filter graph and run FFmpeg from the project folder.
    script, final_label = _build_filter_script(
        final_entries, input_index, has_video, audio_only_recording, limit, font, project, tmp
    )
    (tmp / "filter.txt").write_text(script.replace(";", ";\n"), encoding="utf-8")  # kept for debugging

    if audio_codec == "aac":
        # Keep the original audio bit for bit.
        audio_args = ["-c:a", "copy"]
    else:
        audio_args = ["-c:a", "aac", "-b:a", "320k"]

    cmd = (
        [ffmpeg, "-y", "-hide_banner", "-nostdin", "-loglevel", "error"]
        + inputs
        + ["-filter_complex", script]
        + ["-map", f"[{final_label}]", "-map", f"{audio_input}:a:0"]
        + ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS)]
        + audio_args
        + ["-t", f"{limit:.3f}", "-movflags", "+faststart", out_name]
    )

    log.line(f"Rendering {out_name} with FFmpeg: {WIDTH}x{HEIGHT}, {FPS} frames per second, "
             f"{limit:.1f} seconds, {len(final_entries)} visual(s)...")
    ok, stdout, stderr = run_command(cmd, "FFmpeg", cwd=project)
    if not ok:
        tail = "\n".join(stderr.strip().splitlines()[-8:])
        raise AutoEditError(
            "FFmpeg could not build the video.\n"
            f"FFmpeg said:\n{tail}"
        )
    if not out_path.exists() or out_path.stat().st_size < 1000:
        raise AutoEditError("FFmpeg finished but the video file is empty. Run the command again and check the run log.")
    got = media_duration(out_path)
    log.line(f"Done: {out_path} ({got if got is not None else '?'} s, {out_path.stat().st_size / 1e6:.1f} MB)")
    if preview:
        log.line("This is the first 60 seconds only. When it looks right, run: autoedit render")
    else:
        log.line("Open the file to watch it. To change a visual, edit shotlist.json and run autoedit render again.")
        log.line("To keep editing in Final Cut Pro: autoedit fcp")
    return out_path
