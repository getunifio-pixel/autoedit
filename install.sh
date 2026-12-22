#!/usr/bin/env bash
# autoedit setup for macOS and Linux.
# Run it with one line:
#   curl -fsSL https://raw.githubusercontent.com/getunifio-pixel/autoedit/main/install.sh | bash
# It installs autoedit into ~/autoedit and adds the command "autoedit".
# Running it again updates the code and keeps your projects/ folder and .env file.
set -u

REPO_ZIP_URL="https://github.com/getunifio-pixel/autoedit/archive/refs/heads/main.zip"
INSTALL_DIR="$HOME/autoedit"

step() { printf "\n\033[1m%s\033[0m\n" "$*"; }
ok()   { printf "  ok: %s\n" "$*"; }
fail() { printf "\nError: %s\n" "$*" >&2; exit 1; }

step "autoedit installer"
printf "  autoedit will be installed in %s\n" "$INSTALL_DIR"
printf "  and the command 'autoedit' will be added to your Terminal.\n"
printf "  If you run this again later, your projects and .env file are kept.\n"

step "1/5 Downloading autoedit"
command -v curl >/dev/null 2>&1 || fail "curl is missing on this computer. It comes with macOS and Linux normally."
command -v unzip >/dev/null 2>&1 || fail "unzip is missing on this computer. Install it, then run the installer again."
TMP_DIR="$(mktemp -d)" || fail "Could not make a temporary folder."
cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT
curl -fsSL "$REPO_ZIP_URL" -o "$TMP_DIR/autoedit.zip" || fail "Could not download autoedit. Check your internet connection and run the installer again."
unzip -q "$TMP_DIR/autoedit.zip" -d "$TMP_DIR/src" || fail "Could not unpack the downloaded ZIP."
SRC="$TMP_DIR/src/autoedit-main"
if [ ! -f "$SRC/autoedit.py" ]; then
  SRC="$(find "$TMP_DIR/src" -maxdepth 1 -mindepth 1 -type d | head -n 1)"
fi
[ -f "$SRC/autoedit.py" ] || fail "The downloaded ZIP does not look like autoedit. Try again in a minute."
ok "Downloaded."

step "2/5 Copying files to $INSTALL_DIR"
mkdir -p "$INSTALL_DIR" || fail "Could not create $INSTALL_DIR."
cp "$SRC/autoedit" "$SRC/autoedit.py" "$SRC/README.md" "$SRC/requirements.txt" "$SRC/.env.example" "$SRC/LICENSE" "$INSTALL_DIR/" || fail "Could not copy files."
rm -rf "$INSTALL_DIR/lib" "$INSTALL_DIR/samples"
cp -R "$SRC/lib" "$INSTALL_DIR/lib" || fail "Could not copy files."
cp -R "$SRC/samples" "$INSTALL_DIR/samples" || fail "Could not copy files."
chmod +x "$INSTALL_DIR/autoedit"
if [ ! -f "$INSTALL_DIR/.env" ]; then
  cp "$INSTALL_DIR/.env.example" "$INSTALL_DIR/.env"
  ok "Made your settings file: $INSTALL_DIR/.env"
else
  ok "Kept your existing .env file"
fi
ok "Your projects folder and .env file were not touched."

step "3/5 Setting up Python"
PYTHON_BIN=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then
    if "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
      PYTHON_BIN="$c"
      break
    fi
  fi
done
[ -n "$PYTHON_BIN" ] || fail "Python 3.9 or newer is needed. Install it from https://www.python.org/downloads/ , close Terminal, open it again, and run the installer again."
if [ ! -x "$INSTALL_DIR/.venv/bin/python" ]; then
  "$PYTHON_BIN" -m venv "$INSTALL_DIR/.venv" || fail "Could not make the private Python folder. Install Python from python.org (not only the Xcode tools), then run the installer again."
fi
printf "  Installing the speech package (faster-whisper). This can take 1 to 3 minutes...\n"
"$INSTALL_DIR/.venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip >/dev/null 2>&1 || true
"$INSTALL_DIR/.venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$INSTALL_DIR/requirements.txt" || fail "Could not install faster-whisper. Check your internet connection and run the installer again."
ok "Python is ready."

step "4/5 Checking FFmpeg"
HAS_FFMPEG=0
if command -v ffmpeg >/dev/null 2>&1; then
  HAS_FFMPEG=1
fi
if [ "$(uname -s)" = "Darwin" ] && [ -x "$HOME/Library/Application Support/Overnight/tools/ffmpeg/ffmpeg" ]; then
  HAS_FFMPEG=1
fi
if [ "$HAS_FFMPEG" = "0" ]; then
  if command -v brew >/dev/null 2>&1; then
    printf "  FFmpeg is missing. Installing it with Homebrew (this can take a few minutes)...\n"
    brew install ffmpeg || fail "Homebrew could not install FFmpeg. Run 'brew install ffmpeg', then run the installer again."
    ok "FFmpeg installed."
  else
    fail "FFmpeg is missing. On a Mac: install Homebrew from https://brew.sh , then run 'brew install ffmpeg'. On Linux: install ffmpeg with your package manager (for example: sudo apt install ffmpeg). Then run the installer again."
  fi
else
  ok "FFmpeg is ready."
fi

step "5/5 Adding the 'autoedit' command"
case "$(basename "${SHELL:-/bin/zsh}")" in
  zsh) RC="$HOME/.zshrc" ;;
  *)   RC="$HOME/.bashrc" ;;
esac
LINE='export PATH="$HOME/autoedit:$PATH"'
touch "$RC"
if ! grep -F "$LINE" "$RC" >/dev/null 2>&1; then
  printf '\n# autoedit\n%s\n' "$LINE" >> "$RC"
  ok "Added autoedit to $RC"
else
  ok "autoedit is already added in $RC"
fi

printf "\n\033[1mDone! autoedit is installed.\033[0m\n\n"
printf "Now do these three things:\n\n"
printf "  1. Close this Terminal window and open a new one.\n\n"
printf "  2. Put your two free keys in the settings file:\n"
if [ "$(uname -s)" = "Darwin" ]; then
  printf "       open -e ~/autoedit/.env\n"
else
  printf "       nano ~/autoedit/.env\n"
fi
printf "     Fill in AI_BASE_URL, AI_MODEL, AI_API_KEY and PEXELS_API_KEY.\n"
printf "     The README (section 3) explains each line.\n\n"
printf "  3. Test it on the 54-second sample:\n"
printf "       autoedit plan ~/autoedit/samples/sample_60s.mp4 --script ~/autoedit/samples/sample_60s_script.txt\n"
printf "       autoedit preview\n\n"
printf "Guide: https://github.com/getunifio-pixel/autoedit#readme\n"
