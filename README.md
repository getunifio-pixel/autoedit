# autoedit

autoedit takes one recording of you reading a script and does the basic edit for you:

- it writes **date captions** (every date, year and place you say),
- it adds **b-roll of places** (say "Welcome to Houston" and a Houston clip goes there),
- it adds **pictures of people** you mention (your own cutouts, or a Pexels photo),
- and it adds a photo or a clip for other clear moments in your words.

Then you get two ways to finish:

1. **A Final Cut Pro project (`final.fcpxml`)**: open it in Final Cut Pro and keep editing from there.
2. **A finished 1920×1080 MP4 (`final.mp4`)**: ready to post, built with FFmpeg. Your voice plays untouched.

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

- A computer with macOS, Windows or Linux. (Final Cut Pro project files need a Mac with Final Cut Pro 10.6.6 or newer.)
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
2. **Plan**: the AI model reads the transcript and writes `shotlist.json`, a list of basic visuals with times, type and reason.
   It keeps to the basics:
   - a `date_caption` every time you say a specific date, year or place,
   - a `broll` clip of a place when you say it ("Welcome to Houston" gets a Houston clip),
   - a `person` picture when you say someone's name (a cutout if you put one in the `people/` folder, otherwise a Pexels photo),
   - an `image` or `broll` roughly every 6 to 10 seconds where the words describe something visual,
   - no product ads or abstract filler.
   autoedit checks the plan against your rules: each image, b-roll or person lasts 3 to 6 seconds, screen visuals never overlap each other, and the first 5 seconds stay clean. A date caption is an overlay: it may sit over a visual at the same time. Any entry that breaks a rule is fixed or skipped, and the run log says why.
3. **Fetch**: for every `image`, `broll` and `person` entry, autoedit looks in the `people/` folder first (for people), then searches Pexels (photos for images and people, videos for b-roll), downloads the best match into `assets/`, and lists the creator and source link in `credits.txt`.
   If nothing fits, the entry is skipped and logged. The render still works.

Now you can build the Final Cut Pro project or the finished video:

```
autoedit fcp       # writes final.fcpxml for Final Cut Pro (see Section 5)
autoedit preview   # builds preview.mp4: the first 60 seconds only, for a quick check
autoedit render    # builds final.mp4: the full video, 1920x1080
```

Open `projects/<your recording name>/final.fcpxml` in Final Cut Pro, or watch `preview.mp4` / `final.mp4`.

The final video is always 1920x1080, 30 frames per second, H.264 MP4. Your original recording is never changed.

### How the visuals look

- **Your recording has video**: each image or b-roll covers the full screen for its time, then cuts back to you. B-roll plays from its start; images stay still.
- **Person cutout**: a picture of a person with a transparent background (PNG) is placed in the lower right corner, over you, for its time.
- **Person photo**: a normal photo (no transparent background) fills the screen like an image.
- **Your recording is audio only**: each picture fills the screen with a slow zoom. A plain dark background shows between visuals.
- **Date captions**: clean white text in the lower left for 2.5 seconds, with a short fade in and out. A caption can show over you, over a visual, or over the dark background.

---

## 5. Finish in Final Cut Pro

Run:

```
autoedit fcp
```

It writes `projects/<your recording name>/final.fcpxml`. Double-click it, or in Final Cut Pro choose **File > Import > XML**.

What lands on the timeline:

- **Your original recording** on the main storyline. Its sound is your recording, untouched.
- **Photos, b-roll clips and person pictures** as connected clips above it. Each one covers the full screen for its time and cuts back to you. A person cutout sits in the lower right corner, ready to move or resize.
- **Date captions** as Basic Title text clips (white, bold, lower left), on a lane above anything they cover. The text is editable.

Needs Final Cut Pro 10.6.6 or newer (Final Cut Pro 11 works too). Keep the project folder where it is, because Final Cut Pro links to the original recording, the `people/` pictures and the `assets/` files inside it. To send the project to another Mac, copy the whole `projects/<name>/` folder together with your recording.

After you change `shotlist.json`, run `autoedit fcp` again to get an updated project.

### Your own people cutouts

Put pictures of people in:

```
projects/<your recording name>/people/
```

- Name each file after the person: `Elon Musk.png`, `elon_musk.png`, `Zbigniew Kowalczyk.png`.
- A **PNG with a transparent background** becomes a cutout in the lower right corner (in both the video and the Final Cut Pro project).
- A normal JPG or PNG becomes a full-screen photo.
- If there is no file for a name in your script, autoedit searches Pexels for a photo of that person. If Pexels has nothing, that one is skipped and logged.
- When you say their name in the script, the picture is placed automatically. To change the timing, edit that `person` entry in `shotlist.json`.
- `autoedit` never deletes or uploads the files in `people/`.

---

## 6. Change the plan and render again (fast)

You do not need to transcribe or plan again. Open `shotlist.json`, edit it, save it, then run `autoedit render` or `autoedit fcp` (or `autoedit preview` for the first 60 seconds).

`shotlist.json` is a simple list. Each entry looks like this:

```json
[
  {
    "start": 10.0,
    "end": 14.0,
    "type": "broll",
    "query": "Houston Texas skyline",
    "reason": "Welcome to Houston",
    "asset": "assets/shot_02_broll.mp4"
  },
  {
    "start": 10.5,
    "end": 13.0,
    "type": "date_caption",
    "caption": "March 14, 1989",
    "reason": "Date said"
  },
  {
    "start": 18.5,
    "end": 22.5,
    "type": "person",
    "name": "Zbigniew Kowalczyk",
    "query": "Zbigniew Kowalczyk portrait",
    "reason": "Name said",
    "asset": "people/Zbigniew Kowalczyk.png"
  }
]
```

- **Delete a visual**: delete its whole `{ ... }` block. Check that the comma before or after it still fits.
- **Change the timing**: change `start` and `end` (in seconds).
- **Change a caption**: change the `caption` text. Captions always stay on screen for 2.5 seconds from `start`.
- **Change the search words**: change `query`, then also delete the `"asset"` line of that entry. On the next `render` or `fcp`, autoedit downloads a new matching image or clip from Pexels and fills `asset` in again.
- **Add a visual**: copy an existing image, broll or person block, change its times and `query` (and `name` for a person), remove its `asset` line, and put it in time order.

Rules for edits:

- An `image` or `broll` entry needs `start`, `end`, `type`, `query`.
- A `person` entry needs `start`, `end`, `type`, `name` (and usually `query`).
- A `date_caption` entry needs `start`, `type`, `caption`.
- Screen visuals (image, broll, person) may not overlap each other. If they do, the later one is skipped and the run log says why.
- A `date_caption` may overlap a screen visual; it is drawn on top.
- Every time must be between 0 and the length of your recording.

---

## 7. Files autoedit writes

Everything is in `projects/<your recording name>/`:

```
transcript.json   every word with start and end time, plus sentences
shotlist.json     the visual plan (you edit this)
people/           your own pictures of people (README.txt inside explains the names)
assets/           downloaded images and b-roll clips
credits.txt       creator and source link for every downloaded asset
run.log           the run log: every visual placed, every entry skipped, and why
final.fcpxml      your Final Cut Pro project (after autoedit fcp)
final.mp4         your finished video (after autoedit render)
preview.mp4       the first 60 seconds (after autoedit preview)
tmp/              scratch files from the last render
```

autoedit never writes into your original recording.

---

## 8. Commands

```
autoedit plan <recording> [--script script.txt]   steps 1 to 3: transcribe, plan, download assets
autoedit fcp                                      Final Cut Pro project from shotlist.json
autoedit preview                                  build only the first 60 seconds from shotlist.json
autoedit render                                   build the full video from shotlist.json
autoedit transcribe <recording> [--script script.txt]   step 1 only
```

Options:

- `--script script.txt` fixes names and spellings to match your script.
- `--fresh` transcribes again even if `transcript.json` already exists (use it after you change your script file).

---

## 9. Settings in `.env`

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

## 10. If something goes wrong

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
| `final.fcpxml` does not open in Final Cut Pro | Use Final Cut Pro 10.6.6 or newer. Keep the `projects/<name>/` folder where it is. |

One failed image download never stops the video: that entry is skipped and listed in `run.log`.

---

## 11. Test with the sample

The `samples/` folder has a 54-second test recording (video and audio-only) with its script.
It uses a test pattern instead of a real face, so you can see the cuts clearly.

```
autoedit plan ~/autoedit/samples/sample_60s.mp4 --script ~/autoedit/samples/sample_60s_script.txt
autoedit fcp
autoedit preview
```

If you installed by hand and the folder is not at `~/autoedit`, use your folder path instead.

The Final Cut Pro project appears at `~/autoedit/projects/sample_60s/final.fcpxml`.
To try a person cutout, put a transparent PNG of a person in `~/autoedit/projects/sample_60s/people/` named after someone in the script (for example `Zbigniew Kowalczyk.png`), then run `autoedit render` or `autoedit fcp` again.

Then try the audio-only sample:

```
autoedit plan ~/autoedit/samples/sample_audio.m4a --script ~/autoedit/samples/sample_60s_script.txt
autoedit preview
```

The sample uses the same AI and Pexels keys as your own recordings.

---

## 12. Rights and credits

- Photos and video clips come from Pexels. The Pexels license allows free use; see https://www.pexels.com/license/
  `credits.txt` lists the creator and the source page for every asset. Sharing that credit is good practice.
- The speech model is faster-whisper, running on your computer.
- Your recording, your people pictures and your keys stay on your computer.
- autoedit is free software under the MIT License (see `LICENSE`).
