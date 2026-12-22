"""Step 5: write a Final Cut Pro project (final.fcpxml) from shotlist.json."""

import json
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from common import (
    AutoEditError,
    RunLog,
    find_program,
    get_current,
    load_json,
    media_duration,
    run_command,
)
from render import (
    CAPTION_SECONDS,
    FPS,
    HEIGHT,
    SCREEN_TYPES,
    WIDTH,
    _has_alpha,
    _usable_shots,
    _what,
)

FCPXML_VERSION = "1.11"  # Final Cut Pro 10.6.6 and newer (including Final Cut Pro 11)
BASIC_TITLE_UID = (".../Titles.localized/Bumper:Opener.localized/"
                   "Basic Title.localized/Basic Title.moti")


def _frames(seconds):
    return int(round(float(seconds) * FPS))


def _rational(frames):
    """FCPXML time from a frame count: '5s', '1/2s', '31/6s'."""
    if frames <= 0:
        return "0s"
    f = Fraction(int(frames), FPS)
    if f.denominator == 1:
        return f"{f.numerator}s"
    return f"{f.numerator}/{f.denominator}s"


def _media_info(path):
    """ffprobe details of a media file, or None."""
    try:
        ffprobe = find_program("ffprobe", "FFPROBE_PATH")
    except AutoEditError:
        return None
    ok, out, _ = run_command(
        [ffprobe, "-v", "error", "-show_entries",
         "stream=codec_type,width,height,channels,sample_rate:format=duration", "-of", "json", str(path)],
        "ffprobe",
    )
    if not ok:
        return None
    try:
        data = json.loads(out)
    except Exception:
        return None
    try:
        duration = float((data.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "duration": duration,
        "has_video": video is not None,
        "has_audio": audio is not None,
        "width": video.get("width") if video else None,
        "height": video.get("height") if video else None,
        "channels": audio.get("channels") if audio else None,
        "sample_rate": audio.get("sample_rate") if audio else None,
    }


def _make_fcp_cutout(project, asset_rel, pos, log):
    """Put a transparent cutout where the render puts it, on a full 1920x1080 transparent PNG.

    Final Cut Pro then shows the cutout in the lower right corner, ready to move or resize.
    Returns the new relative path, or None when FFmpeg fails.
    """
    src = project / asset_rel
    rel = f"assets/shot_{pos:02d}_person_fcp.png"
    out = project / rel
    ffmpeg = find_program("ffmpeg", "FFMPEG_PATH")
    graph = (
        "[0:v]format=rgba[bg];"
        "[1:v]scale=900:640:force_original_aspect_ratio=decrease[fg];"
        "[bg][fg]overlay=x=W-w-100:y=H-h:format=auto,format=rgba[out]"
    )
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=black@0.0:s={WIDTH}x{HEIGHT}:r={FPS}",
        "-i", str(src),
        "-filter_complex", graph,
        "-map", "[out]", "-frames:v", "1", "-update", "1", str(out),
    ]
    ok, _out, err = run_command(cmd, "FFmpeg")
    if not ok or not out.exists() or out.stat().st_size < 500:
        log.line(f"NOTE: could not place cutout {asset_rel} for Final Cut Pro; using the picture as it is.")
        return None
    return rel


def _title_xml(caption, start_f, dur_f, lane, index):
    text = caption["caption"]
    ts = f"ts{index}"
    name = text if len(text) <= 40 else text[:40]
    return (
        f'<title ref="rTitle" lane="{lane}" offset="{_rational(start_f)}" name={quoteattr(name)} '
        f'duration="{_rational(dur_f)}" start="3600s">'
        f'<param name="Position" key="9999/999166631/999166633/1/100/101" value="-420 -185"/>'
        f'<text><text-style ref="{ts}">{escape(text)}</text-style></text>'
        f'<text-style-def id="{ts}"><text-style font="Helvetica Neue" fontSize="28" fontFace="Bold" '
        f'fontColor="1 1 1 1" alignment="left"/></text-style-def></title>'
    )


def _build_fcpxml(project, recording, duration, final_entries, log):
    """Return the FCPXML text for the project."""
    project = Path(project)
    total_frames = max(1, _frames(duration))
    rec_info = _media_info(recording) or {}
    rec_duration = rec_info.get("duration") or duration
    rec_dur_frames = max(total_frames, _frames(rec_duration))
    suffix = recording.suffix.lower()
    has_video = bool(rec_info.get("has_video", suffix in (".mp4", ".mov")))
    has_audio = bool(rec_info.get("has_audio", True))
    channels = rec_info.get("channels") or 2
    try:
        rate = int(rec_info.get("sample_rate") or 48000)
    except (TypeError, ValueError):
        rate = 48000

    resources = [
        f'<format id="r1" name="FFVideoFormat1080p30" frameDuration="1/30s" '
        f'width="{WIDTH}" height="{HEIGHT}" colorSpace="1-1-1 (Rec. 709)"/>',
        f'<effect id="rTitle" name="Basic Title" uid={quoteattr(BASIC_TITLE_UID)}/>',
    ]
    asset_ids = {}
    counter = [2]

    def add_asset(path, attrs):
        key = str(path)
        if key in asset_ids:
            return asset_ids[key]
        rid = f"r{counter[0]}"
        counter[0] += 1
        asset_ids[key] = rid
        resources.append(
            f'<asset id="{rid}" name={quoteattr(Path(path).stem)} start="0s" {attrs}>'
            f'<media-rep kind="original-media" src={quoteattr(Path(path).resolve().as_uri())}/></asset>'
        )
        return rid

    rec_attrs = [
        f'duration="{_rational(rec_dur_frames)}"',
        f'hasVideo="{1 if has_video else 0}"',
        f'hasAudio="{1 if has_audio else 0}"',
        'format="r1"',
    ]
    if has_video:
        rec_attrs.append('videoSources="1"')
    if has_audio:
        rec_attrs.append(f'audioSources="1" audioChannels="{channels}" audioRate="{rate}"')
    rec_id = add_asset(recording, " ".join(rec_attrs))

    # First pass: check each visual, its media, and register its asset.
    visual_plans = []
    skipped = 0
    for e in final_entries:
        if e["type"] not in SCREEN_TYPES:
            continue
        start_f = _frames(e["start"])
        end_f = max(start_f + 1, _frames(e["end"]))
        dur_f = min(end_f - start_f, total_frames - start_f)
        if dur_f <= 0:
            skipped += 1
            log.line(f"SKIPPED {e['type']} '{_what(e)}': it falls outside the project length.")
            continue
        asset_path = project / e["asset"]
        if not asset_path.exists():
            skipped += 1
            log.line(f"SKIPPED {e['type']} '{_what(e)}': the file {e['asset']} is missing.")
            continue
        info = _media_info(asset_path) or {}

        if e["type"] == "broll":
            if info.get("has_video") is False:
                skipped += 1
                log.line(f"SKIPPED broll '{_what(e)}': {e['asset']} has no video.")
                continue
            source_frames = _frames(info.get("duration") or 0)
            if source_frames <= 0:
                skipped += 1
                log.line(f"SKIPPED broll '{_what(e)}': I cannot read the length of {e['asset']}.")
                continue
            if dur_f > source_frames:
                log.line(f"NOTE broll '{_what(e)}': the clip is {source_frames / FPS:.1f}s long, so it is "
                         f"{source_frames / FPS:.1f}s in Final Cut Pro instead of {dur_f / FPS:.1f}s.")
                dur_f = source_frames
            rid = add_asset(
                asset_path,
                f'duration="{_rational(source_frames)}" hasVideo="1" hasAudio="0" format="r1" videoSources="1"',
            )
            name = _what(e) or asset_path.stem
            visual_plans.append({
                "start_f": start_f, "dur_f": dur_f,
                "make_xml": (lambda lane, rid=rid, start_f=start_f, dur_f=dur_f, name=name:
                             f'<asset-clip ref="{rid}" lane="{lane}" offset="{_rational(start_f)}" '
                             f'name={quoteattr(name[:60])} start="0s" duration="{_rational(dur_f)}">'
                             f'<adjust-conform type="fill"/></asset-clip>'),
            })
            continue

        # Still pictures: image, person photo, or person cutout.
        is_cutout = e["type"] == "person" and _has_alpha(asset_path)
        still_path = asset_path
        if is_cutout:
            placed = _make_fcp_cutout(project, e["asset"], e["pos"], log)
            if placed:
                still_path = project / placed
        rid = add_asset(still_path, 'duration="0s" hasVideo="1" format="r1" videoSources="1"')
        if e["type"] == "person":
            name = e.get("name") or e.get("query") or "person"
        else:
            name = _what(e) or asset_path.stem
        conform = "" if (is_cutout and still_path != asset_path) else '<adjust-conform type="fill"/>'
        visual_plans.append({
            "start_f": start_f, "dur_f": dur_f,
            "make_xml": (lambda lane, rid=rid, start_f=start_f, dur_f=dur_f, name=name, conform=conform:
                         f'<asset-clip ref="{rid}" lane="{lane}" offset="{_rational(start_f)}" '
                         f'name={quoteattr(name[:60])} start="0s" duration="{_rational(dur_f)}">'
                         f'{conform}</asset-clip>'),
        })

    # Second pass: lanes. Connected items that overlap must sit in different lanes.
    # Screen visuals go first (lower lanes); captions go on a lane above anything they cover.
    active = []

    def take_lane(start_f, dur_f, min_lane=1):
        used = {l for (s, e, l) in active if s < start_f + dur_f and start_f < e}
        lane = min_lane
        while lane in used:
            lane += 1
        active.append((start_f, start_f + dur_f, lane))
        return lane

    connected = []  # (start_f, xml)
    for v in sorted(visual_plans, key=lambda x: (x["start_f"], x["dur_f"])):
        lane = take_lane(v["start_f"], v["dur_f"])
        connected.append((v["start_f"], v["make_xml"](lane)))

    captions = sorted((e for e in final_entries if e["type"] == "date_caption"), key=lambda x: x["start"])
    for n, c in enumerate(captions, 1):
        start_f = _frames(c["start"])
        dur_f = min(_frames(CAPTION_SECONDS), total_frames - start_f)
        if dur_f <= 0:
            continue
        overlapping = [l for (s, e, l) in active if s < start_f + dur_f and start_f < e]
        min_lane = (max(overlapping) + 1) if overlapping else 1
        lane = take_lane(start_f, dur_f, min_lane)
        connected.append((start_f, _title_xml(c, start_f, dur_f, lane, n)))

    connected.sort(key=lambda x: x[0])
    inner = "\n".join(xml for _s, xml in connected)
    primary = (
        f'<asset-clip ref="{rec_id}" offset="0s" name={quoteattr(recording.stem)} start="0s" '
        f'duration="{_rational(total_frames)}" format="r1" tcFormat="NDF" audioRole="dialogue">\n'
        f'{inner}\n</asset-clip>'
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
        f'<fcpxml version="{FCPXML_VERSION}">\n<resources>\n'
        + "\n".join(resources)
        + '\n</resources>\n<event name="autoedit">\n'
        + f'<project name={quoteattr(recording.stem)}>\n'
        + f'<sequence duration="{_rational(total_frames)}" format="r1" tcStart="0s" tcFormat="NDF" '
          'audioLayout="stereo" audioRate="48k">\n<spine>\n'
        + primary
        + '\n</spine>\n</sequence>\n</project>\n</event>\n</fcpxml>\n'
    )
    return xml, len(visual_plans), len(captions), skipped


def run_fcp_command():
    project = get_current()
    log = RunLog(project)
    shots = load_json(project / "shotlist.json")
    transcript = load_json(project / "transcript.json")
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

    log.step("Final Cut Pro project")
    duration = media_duration(recording) or float(transcript.get("duration") or 0)
    if not duration or duration <= 0:
        raise AutoEditError("I cannot read the length of the recording. Check that it plays, then try again.")

    candidates = _usable_shots(shots, duration, log, window_name=False)
    need = {e["pos"] for e in candidates if e["type"] in SCREEN_TYPES}

    from fetch import ensure_assets_for_render
    usable_assets = ensure_assets_for_render(project, shots, log, only_positions=need)

    final_entries = []
    for e in candidates:
        if e["type"] in SCREEN_TYPES:
            asset = shots[e["pos"] - 1].get("asset")
            if e["pos"] not in usable_assets or not asset or not (project / asset).exists():
                log.line(f"SKIPPED {e['type']} '{_what(e)}' at {e['start']:.1f}s: it has no asset file.")
                continue
            e["asset"] = asset
        final_entries.append(e)

    xml, n_visuals, n_captions, n_skipped = _build_fcpxml(project, recording, duration, final_entries, log)
    try:
        ET.fromstring(xml)
    except ET.ParseError as e:
        raise AutoEditError(f"I could not build a valid Final Cut Pro file ({e}). Check the wording in shotlist.json.")

    out = project / "final.fcpxml"
    out.write_text(xml, encoding="utf-8")
    log.line(f"Done: {out}")
    log.line(f"{n_visuals} visual clip(s) and {n_captions} date caption(s) are on the timeline"
             + (f", {n_skipped} entry(s) skipped." if n_skipped else "."))
    log.line("Open it: double-click final.fcpxml, or in Final Cut Pro choose File > Import > XML.")
    log.line("Keep the project folder where it is: Final Cut Pro links to the original recording, "
             "the people pictures and the assets folder inside it.")
    log.line("Needs Final Cut Pro 10.6.6 or newer (Final Cut Pro 11 works too).")
    return out
