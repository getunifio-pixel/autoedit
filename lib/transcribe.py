"""Step 1: transcribe the recording with faster-whisper and save transcript.json."""

import os
import sys
from pathlib import Path

from common import (
    AutoEditError,
    APP_WHISPER_HOME,
    RunLog,
    check_recording,
    env_get,
    find_program,
    load_env,
    media_duration,
    project_dir,
    run_command,
    save_json,
    set_current,
)
from script_fix import correct_with_script

DEFAULT_MODEL = "small.en"


def _extract_audio(recording, project, log):
    """Pull a 16 kHz mono WAV from the recording. The original is only read."""
    ffmpeg = find_program("ffmpeg", "FFMPEG_PATH")
    tmp = project / "tmp"
    tmp.mkdir(exist_ok=True)
    wav = tmp / "audio_16k.wav"
    log.line(f"Reading audio from {recording.name} (your original file is not changed)...")
    ok, out, err = run_command(
        [ffmpeg, "-y", "-i", str(recording), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
        "FFmpeg",
    )
    if not ok or not wav.exists() or wav.stat().st_size < 1000:
        tail = "\n".join((err or out).strip().splitlines()[-4:])
        raise AutoEditError(
            f"FFmpeg could not read the audio from {recording.name}.\n"
            "The file may be damaged or may not contain sound.\n"
            f"FFmpeg said: {tail}"
        )
    return wav


def _load_whisper():
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise AutoEditError(
            "The transcription package is not installed.\n"
            "Open the README and follow the setup steps (pip install faster-whisper), then try again."
        )
    return WhisperModel


def _transcribe_audio(wav, log):
    """Run faster-whisper. Returns (language, duration, words, segments)."""
    model_name = env_get("WHISPER_MODEL", DEFAULT_MODEL)
    language = env_get("WHISPER_LANGUAGE", "en")
    if language.lower() in ("auto", "any", ""):
        language = None

    # On this computer the speech model is already stored by the Overnight app.
    if not os.environ.get("HF_HOME") and APP_WHISPER_HOME.exists():
        os.environ["HF_HOME"] = str(APP_WHISPER_HOME)

    WhisperModel = _load_whisper()
    log.line(f"Transcribing with the speech model '{model_name}'.")
    log.line("The first run can download the model (a few hundred MB). Later runs are faster.")
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
    except Exception as e:
        raise AutoEditError(
            f"I could not load the speech model '{model_name}'.\n"
            "Check your internet connection on the first run, or set WHISPER_MODEL in .env "
            "to a smaller model such as tiny.en.\n"
            f"Details: {e}"
        )
    try:
        segments_iter, info = model.transcribe(
            str(wav),
            language=language,
            word_timestamps=True,
            beam_size=5,
        )
    except Exception as e:
        raise AutoEditError(f"The speech model failed to read the audio.\nDetails: {e}")

    words = []
    segments = []
    print("  ", end="", flush=True)
    for seg in segments_iter:
        text = seg.text.strip()
        if text:
            segments.append({"start": round(seg.start, 3), "end": round(seg.end, 3), "text": text})
            print(text + " ", end="", flush=True)
        for w in seg.words or []:
            word = (w.word or "").strip()
            if not word:
                continue
            words.append({"word": word, "start": round(float(w.start), 3), "end": round(float(w.end), 3)})
    print()
    detected = getattr(info, "language", None) or language or "en"
    duration = getattr(info, "duration", None)
    return detected, duration, words, segments


def run_transcribe_command(recording_text, script_text=None, fresh=False):
    load_env()
    recording = check_recording(recording_text)
    project = project_dir(recording)
    set_current(project)
    log = RunLog(project)
    transcript_path = project / "transcript.json"

    script = None
    if script_text:
        script = Path(script_text).expanduser().resolve()
        if not script.exists():
            raise AutoEditError(
                f"I cannot find the script file: {script}\n"
                "Check the path, or run without --script."
            )
        if not script.is_file():
            raise AutoEditError(f"{script} is not a file. Give me the script.txt file.")

    # Reuse an existing transcript when it fits, so a fix does not cost a full retake.
    if transcript_path.exists() and not fresh:
        try:
            old = __import__("json").loads(transcript_path.read_text(encoding="utf-8"))
        except Exception:
            old = None
        same_recording = bool(old) and old.get("recording") == str(recording)
        script_ok = (script is None) or bool(old and old.get("corrected_with_script"))
        if same_recording and script_ok and old.get("words"):
            log.step("Transcription")
            log.line(f"Using the existing transcript.json for {recording.name}.")
            log.line("Add --fresh to transcribe again.")
            return transcript_path

    log.step("Transcription")
    log.line(f"Recording: {recording}")
    log.line(f"Project folder: {project}")

    wav = _extract_audio(recording, project, log)
    try:
        language, duration, words, segments = _transcribe_audio(wav, log)
    finally:
        try:
            wav.unlink(missing_ok=True)
        except OSError:
            pass

    if not words:
        raise AutoEditError(
            "I heard no words in the recording. Check that the recording has clear speech and try again."
        )

    corrected = False
    changes = []
    if script is not None:
        try:
            script_content = script.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise AutoEditError(
                f"I cannot read {script.name} as text. Save it as UTF-8 and try again."
            )
        words, changes = correct_with_script(words, script_content)
        corrected = True
        log.line(f"Script check: {len(changes)} word(s) changed to the spelling in {script.name}.")
        for ch in changes[:8]:
            log.line(f"  '{ch['old']}' -> '{ch['new']}'")
        if len(changes) > 8:
            log.line(f"  ... and {len(changes) - 8} more (see transcript.json words).")

    probed = media_duration(recording)
    if probed:
        duration = probed
    if duration is None and words:
        duration = words[-1]["end"]

    text = " ".join(w["word"] for w in words)
    transcript = {
        "recording": str(recording),
        "duration": round(float(duration), 3) if duration else None,
        "language": language,
        "model": env_get("WHISPER_MODEL", DEFAULT_MODEL),
        "corrected_with_script": corrected,
        "text": text,
        "words": words,
        "segments": segments,
    }
    save_json(transcript_path, transcript)

    log.line(f"Done. {len(words)} words, {len(segments)} sentence(s), length {transcript['duration']} s.")
    log.line(f"Saved: {transcript_path}")
    return transcript_path
