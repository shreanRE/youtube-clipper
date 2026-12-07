#!/usr/bin/env sh
# Launch YT Clipper on macOS / Linux.
cd "$(dirname "$0")" || exit 1
PY=python3
command -v $PY >/dev/null 2>&1 || PY=python
$PY -c "import flask, yt_dlp, imageio_ffmpeg" 2>/dev/null || $PY -m pip install -r requirements.txt
( sleep 2; (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:5000) || open http://127.0.0.1:5000 ) >/dev/null 2>&1 &
exec $PY app.py
