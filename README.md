# autoedit

autoedit takes one recording of you reading a script and adds images, b-roll clips and date captions over it.
Your voice plays untouched the whole way through. You can change the visual plan in a simple text file and render again.

Everything runs on your own computer. Python and FFmpeg are the only programs you install.

**Website (share this link):** https://autoedit-d0734i.freebuff.site

## Quick start for macOS and Linux

Paste this one line in Terminal and press Enter:

```
curl -fsSL https://raw.githubusercontent.com/getunifio-pixel/autoedit/main/install.sh | bash
```

It installs autoedit in `~/autoedit`, adds the `autoedit` command, sets up the Python packages in a private folder, and checks FFmpeg (it installs FFmpeg with Homebrew when Homebrew is there). Running it again later updates the code and keeps your `projects/` folder and `.env`.

Then close Terminal, open a new one, and continue at **Section 3: Set up your keys**.
The manual install steps are in Section 2 for Windows and for anyone who prefers to do it by hand.

---

## 1. What you need

- A computer with macOS, Windows or Linux.
- Python 3.9 or newer.
- FFmpeg.
- An internet connection.
- Two free keys:
  - an AI model key (any service that uses the OpenAI chat API format: OpenAI, OpenRouter, Groq, a local model, ...),
  - a Pexels key for free photos and videos.

---

## 2. Install by hand (once)

### Step 1: Get the autoedit folder

Download the ZIP from the GitHub page (green **Code** button, then **Download ZIP**) and unzip it.
Or, if you use git:

```
git clone https://github.com/getunifio-pixel/autoedit.git
```

You now have a folder called `autoedit`.

### Step 2: Open Terminal

- macOS: press `Cmd + Space`, type `Terminal`, press Enter.
- Windows: open **PowerShell**.

Go to the autoedit folder. For example:

```
cd ~/Downloads/autoedit-main
```

Tip: type `cd ` (with a space), drag the autoedit folder into the Terminal window, then press Enter.

### Step 3: Install FFmpeg

- macOS (with Homebrew from https://brew.sh):

  ```
  brew install ffmpeg
  ```

- Windows (with winget):

  ```
  winget install ffmpeg
  ```

Check it works:

```
ffmpeg -version
```

You should see a version line. If not, close and reopen Terminal, then check again.

### Step 4: Install the Python package

In the autoedit folder, type these two lines, one at a time:

macOS / Linux:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows PowerShell:

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

This installs `faster-whisper` (the speech-to-text package) into a private folder `.venv` inside autoedit.
It takes one or two minutes and does not touch anything else on your computer.

If Terminal says Python is not found: install Python 3 from https://www.python.org/downloads/ first, close Terminal, open it again.

### Step 5: Run it

macOS / Linux:

```
./autoedit
```

Windows:

```
.venv\Scripts\python autoedit.py
```

You should see the list of commands.

On macOS you can make `autoedit` work from any folder, once:

```
echo "export PATH=\"\$PATH:$(pwd)\"" >> ~/.zshrc
```

Close Terminal, open it again, then type `autoedit` to test.

---

## 3. Set up your keys

autoedit keeps every key in one file called `.env` in the autoedit folder. The file is private: never share it.

Create your `.env` from the template:

macOS:

```
cp .env.example .env
open -e .env
```

Windows:

```
copy .env.example .env
notepad .env
```

Fill in these lines and save:

```
AI_BASE_URL=https://api.openai.com/v1
AI_MODEL=gpt-4o-mini
AI_API_KEY=your-ai-key
PEXELS_API_KEY=your-pexels-key
```

- **AI_BASE_URL** is your AI service address. It usually ends with `/v1`. Any service with an OpenAI-compatible chat API works. Use the address and a model name from that service's own guide.
- **AI_MODEL** is the model name, for example `gpt-4o-mini`, `gpt-4o`, or a model name from your provider.
- **PEXELS_API_KEY**: make a free key at https://www.pexels.com/api/new/ and paste it here.

You can check the file later with `open -e .env` (macOS) or `notepad .env` (Windows).

---

## 4. Make your first video

Put your recording and (if you have it) your `script.txt` anywhere you like. Then run:

```
autoedit plan "/full/path/to/your-recording.mp4" --script "/full/path/to/script.txt"
```

- A recording can be video (`mp4`, `mov`) or audio only (`m4a`, `wav`, `mp3`).
- `--script` is optional. When you give it, autoedit fixes names and spellings to match your script.
- Put quotes around paths that have spaces.

`plan` runs three steps and saves everything in `projects/<your recording name>/`:

1. **Transcribe**: faster-whisper writes `transcript.json` (every word with start and end time).
   The first run downloads the speech model once (a few hundred MB).
2. **Plan**: the AI model reads the transcript and writes `shotlist.json`, a list of visuals with times, type, search words, caption and reason.
   autoedit checks the plan against your rules:
   - a `date_caption` every time you say a specific date, year or place,
   - an `image` or `broll` roughly every 6 to 10 seconds where the words describe something visual,
   - each image or b-roll lasts 3 to 6 seconds,
   - two visuals never overlap,
   - the first 5 seconds stay clean.
   Any entry that breaks a rule is fixed or skipped, and the run log says why.
3. **Fetch**: for every `image` and `broll` entry, autoedit searches Pexels (photos for images, videos for b-roll), downloads the best match into `assets/`, and lists the creator and source link in `credits.txt`.
   If nothing fits, the entry is skipped and logged. The render still works.

Next, make a quick check of the first 60 seconds:

```
autoedit preview
```

Open `projects/<your recording name>/preview.mp4` and watch it.
When it looks right, build the full video:

```
autoedit render
```

Open `projects/<your recording name>/final.mp4`.

The final video is always 1920x1080, 30 frames per second, H.264 MP4. Your original recording is never changed.

### How the visuals look

- **Your recording has video**: each image or b-roll covers the full screen for its time, then cuts back to you. B-roll plays from its start; images stay still.
- **Your recording is audio only**: each image fills the screen with a slow zoom. A plain dark background shows between visuals.
- **Date captions**: clean white text in the lower left for 2.5 seconds, with a short fade in and out. A caption shows over you (or over the dark background for audio-only recordings), because captions never overlap an image or clip.

---

## 5. Change the plan and render again (fast)

You do not need to transcribe or plan again. Open `shotlist.json`, edit it, save it, then run:

```
autoedit render
```

`shotlist.json` is a simple list. Each entry looks like this:

```json
[
  {
    "start": 6.2,
    "end": 10.1,
    "type": "image",
    "query": "old radio repair shop",
    "reason": "Father repairs radios",
    "asset": "assets/shot_01_image.jpg"
  },
  {
    "start": 10.5,
    "end": 13.0,
    "type": "date_caption",
    "caption": "March 14, 1989",
    "reason": "Date said"
  }
]
```

- **Delete a visual**: delete its whole `{ ... }` block. Check that the comma before or after it still fits.
- **Change the timing**: change `start` and `end` (in seconds).
- **Change a caption**: change the `caption` text. Captions always stay on screen for 2.5 seconds from `start` (the tool recalculates `end`).
- **Change the search words**: change `query`, then also delete the `"asset"` line of that entry. On the next `render`, autoedit downloads a new matching image or clip from Pexels and fills `asset` in again.
- **Add a visual**: copy an existing image or b-roll block, change its times and `query`, remove its `asset` line, and put it in time order. `render` downloads its asset.

Rules for edits:

- An `image` or `broll` entry needs `start`, `end`, `type`, `query`.
- A `date_caption` entry needs `start`, `type`, `caption`.
- Entries may not overlap. If they do, the later one is skipped and the run log says why.
- Every time must be between 0 and the length of your recording.

`preview` works the same way: it uses the edited `shotlist.json` and builds only the first 60 seconds into `preview.mp4`.

---

## 6. Files autoedit writes

Everything is in `projects/<your recording name>/`:

```
transcript.json   every word with start and end time, plus sentences
shotlist.json     the visual plan (you edit this)
assets/           downloaded images and b-roll clips
credits.txt       creator and source link for every downloaded asset
run.log           the run log: every visual placed, every entry skipped, and why
final.mp4         your finished video (after autoedit render)
preview.mp4       the first 60 seconds (after autoedit preview)
tmp/              scratch files from the last render
```

autoedit never writes into your original recording.

---

## 7. Commands

```
autoedit plan <recording> [--script script.txt]   steps 1 to 3: transcribe, plan, download assets
autoedit preview                                  build only the first 60 seconds from shotlist.json
autoedit render                                   build the full video from shotlist.json
autoedit transcribe <recording> [--script script.txt]   step 1 only
```

Options:

- `--script script.txt` fixes names and spellings to match your script.
- `--fresh` transcribes again even if `transcript.json` already exists (use it after you change your script file).

---

## 8. Settings in `.env`

| Name | Meaning | Default |
| --- | --- | --- |
| `AI_BASE_URL` | Address of your AI service (OpenAI-compatible). Usually ends with `/v1`. | - |
| `AI_MODEL` | Model name at that service. | - |
| `AI_API_KEY` | Your AI key. | - |
| `PEXELS_API_KEY` | Your Pexels key. | - |
| `WHISPER_MODEL` | Speech model: `tiny.en` (fastest), `base.en`, `small.en` (good), `medium.en` (best, slow). | `small.en` |
| `WHISPER_LANGUAGE` | Language of your recording, or `auto` to guess. For a non-English language also set `WHISPER_MODEL=small`. | `en` |
| `FONT_PATH` | Full path of a `.ttf` font for the captions. Only needed if autoedit cannot find a font. | - |
| `FFMPEG_PATH`, `FFPROBE_PATH` | Only if autoedit cannot find FFmpeg. | - |

---

## 9. If something goes wrong

autoedit prints a plain message about what to fix. The same messages are in `run.log`.

| Message starts with | What to do |
| --- | --- |
| `I cannot find the recording` | Check the path. Put quotes around paths with spaces. |
| `I cannot read .txt. Supported recordings are...` | Give a recording file: mp4, mov, m4a, wav or mp3. |
| `FFmpeg is not installed` | Do Step 3 in Install. |
| `The transcription package is not installed` | Do Step 4 in Install. |
| `I could not load the speech model` | Check your internet. On a slow connection set `WHISPER_MODEL=tiny.en` in `.env`. |
| `Your AI settings are not complete` | Fill in the missing lines in `.env` (Section 3). |
| `The AI service refused your key` | Check `AI_API_KEY` and `AI_BASE_URL` in `.env`. |
| `The AI service says the address or the model is wrong` | Check `AI_BASE_URL` (usually ends with `/v1`) and `AI_MODEL`. |
| `Pexels is not set up yet` | Put your Pexels key in `.env`. |
| `Pexels refused your key` | Check `PEXELS_API_KEY` in `.env`. |
| `shotlist.json is not valid JSON` (after you edited it) | The file has a missing comma, quote or bracket. Fix it, or run `autoedit plan` again. |

One failed image download never stops the video: that entry is skipped and listed in `run.log`.

---

## 10. Test with the sample

The `samples/` folder has a 54-second test recording (video and audio-only) with its script.
It uses a test pattern instead of a real face, so you can see the cuts clearly.

```
autoedit plan ~/autoedit/samples/sample_60s.mp4 --script ~/autoedit/samples/sample_60s_script.txt
autoedit preview
```

If you installed by hand and the folder is not at `~/autoedit`, use your folder path instead.

Then try the audio-only sample:

```
autoedit plan ~/autoedit/samples/sample_audio.m4a --script ~/autoedit/samples/sample_60s_script.txt
autoedit preview
```

The sample uses the same AI and Pexels keys as your own recordings.

---

## 11. Rights and credits

- Photos and video clips come from Pexels. The Pexels license allows free use; see https://www.pexels.com/license/
  `credits.txt` lists the creator and the source page for every asset. Sharing that credit is good practice.
- The speech model is faster-whisper, running on your computer.
- Your recording and your keys stay on your computer.
- autoedit is free software under the MIT License (see `LICENSE`).
