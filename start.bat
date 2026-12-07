@echo off
cd /d "%~dp0"
python -c "import flask, yt_dlp, imageio_ffmpeg" 2>nul || python -m pip install -r requirements.txt
start "" http://127.0.0.1:5000
python app.py
