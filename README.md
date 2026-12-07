# YT Clipper

Paste a YouTube link, mark time ranges while you watch, then download each range as its own clip
(MP4 video or MP3 audio) or merge several ranges into one edited video. Everything runs locally on your computer.

---

## 1. Requirements

| What | Version | Why |
|---|---|---|
| [Python](https://www.python.org/downloads/) | 3.10 or newer | Runs the app |
| [Node.js](https://nodejs.org/) **or** [Deno](https://deno.com/) | Node 20+ / any recent Deno | yt-dlp needs a JavaScript runtime to read YouTube |
| Internet connection | | To stream and download videos |

You do **not** need to install ffmpeg separately. A copy comes with the `imageio-ffmpeg` Python package.
If ffmpeg is already on your PATH, the app uses that one.

Check what you have:

```
python --version
node --version
```

(On macOS/Linux use `python3 --version`.)

### Installing the prerequisites from the command line

**Windows** (winget, built into Windows 10/11):

```powershell
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
```

**macOS** (Homebrew):

```bash
brew install python node
```

**Ubuntu / Debian:**

```bash
sudo apt update
sudo apt install python3 python3-pip python3-venv nodejs
```

Close and reopen the terminal after installing so the new commands are found.

---

## 2. Install the app

Open a terminal **in this folder** (the one containing `app.py`).

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

> If PowerShell refuses to run `Activate.ps1`, run this once and try again:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The virtual environment (`.venv`) is optional but keeps these packages separate from the rest of your system.
To skip it, just run the last `pip install -r requirements.txt` line.

`requirements.txt` installs:

- **flask**: the small local web server
- **yt-dlp[default]**: downloads from YouTube, plus its JavaScript challenge solver
- **imageio-ffmpeg**: a bundled ffmpeg used to cut, convert and merge clips

---

## 3. Launch

### Option A: one-click launcher

- **Windows:** double-click `start.bat`
- **macOS / Linux:** run `sh start.sh` (or `chmod +x start.sh` once, then `./start.sh`)

The launcher installs any missing packages, starts the server, and opens the app in your browser.
If you use a virtual environment, activate it first and run the launcher from that terminal.

### Option B: manually

```powershell
# Windows (activate the venv first if you made one)
.\.venv\Scripts\Activate.ps1
python app.py
```

```bash
# macOS / Linux
source .venv/bin/activate
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.

On startup the terminal prints which ffmpeg and JavaScript runtime it found and where clips are saved:

```
ffmpeg: ...\bin\ffmpeg.exe
JS runtimes for YouTube: node
Clips are saved to: ...\downloads
Open http://127.0.0.1:5000
```

**To stop the app**, press `Ctrl + C` in that terminal.

---

## 4. How to use it

1. Paste a YouTube URL in the top bar and press **Enter**. The video loads in the player.
2. Press **I** where a part starts, **O** where it ends, then **Enter** to add it as a clip.
   Clips show as colored bars on the timeline. Click the timeline to jump around.
3. Adjust clips in the list on the right:
   - type exact times (`1:23.5`, `83.5` or `1:02:03`)
   - **⇤ / ⇥** set the start or end to the current playback time
   - rename, preview, reorder with **↑ ↓**, or delete
4. Choose **Video (MP4)** or **Audio only (MP3)** and a max quality, then:
   - **⬇ Download selected**: one file per checked clip
   - **⧉ Merge into one**: joins the checked clips, in list order, into a single file
5. Watch progress under **Downloads**. Finished files can be opened or saved from there and are stored
   in the `downloads/` folder (**📁 Downloads** opens it on Windows).

Marks are saved automatically in your browser for each video. Use **Export / Import** to save them as a
`.json` file or share them, and **Copy as timestamp list** to paste them elsewhere.

### Keyboard shortcuts

| Key | Action |
|---|---|
| Space / K | Play / pause |
| ← / → | Back / forward 1 s |
| Shift + ← / → | Back / forward 5 s |
| , / . | Back / forward 0.1 s |
| I / O | Mark in / mark out |
| Enter | Add the marked range as a clip |
| P | Preview the selected clip |
| Esc | Clear pending marks |

---

## 5. Troubleshooting

| Problem | Fix |
|---|---|
| `python` not found | Install Python and tick **"Add python.exe to PATH"**, or use `py` (Windows) / `python3` (macOS/Linux). |
| `No module named flask` (or `yt_dlp`) | Activate the venv, then run `python -m pip install -r requirements.txt` again. |
| Downloads fail with "Sign in to confirm…", "n challenge" or missing formats | Install Node.js or Deno, then update yt-dlp: `python -m pip install -U "yt-dlp[default]"`. YouTube changes often, so keeping yt-dlp up to date fixes most download errors. |
| "ffmpeg is not installed" | Run `python -m pip install imageio-ffmpeg`, then restart the app. |
| Player says the owner doesn't allow embedding | The video can't play inside the app, but you can still type times by hand and download. |
| Port 5000 already in use | Close the other program, or change `port=5000` at the bottom of `app.py`. |

---

## Project layout

```
app.py             local server: video info, clip download, merge
static/index.html  the web page (player, timeline, clip list)
requirements.txt   Python packages
start.bat          Windows launcher
start.sh           macOS / Linux launcher
downloads/         your clips (created automatically)
bin/               bundled ffmpeg copy (created automatically)
```

Only download videos you own or have permission to use.
