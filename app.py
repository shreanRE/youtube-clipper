"""
YT Clipper - put YouTube videos in, mark time ranges, download/merge clips.

Run:  python app.py   then open http://127.0.0.1:5000
"""
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, abort
import yt_dlp
from yt_dlp.utils import download_range_func

BASE = Path(__file__).resolve().parent
DOWNLOADS = BASE / "downloads"
TMP = DOWNLOADS / ".tmp"
BIN = BASE / "bin"
DOWNLOADS.mkdir(exist_ok=True)
TMP.mkdir(exist_ok=True)


def find_ffmpeg() -> Path:
    """Use ffmpeg from PATH, else copy the one bundled with imageio-ffmpeg into ./bin."""
    on_path = shutil.which("ffmpeg")
    if on_path:
        return Path(on_path)
    target = BIN / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not target.exists():
        import imageio_ffmpeg
        BIN.mkdir(exist_ok=True)
        shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), target)
    return target


FFMPEG = find_ffmpeg()
# yt-dlp's partial-download (time range) check only looks on PATH, so expose our copy there.
os.environ["PATH"] = str(FFMPEG.parent) + os.pathsep + os.environ.get("PATH", "")

# Let yt-dlp solve YouTube's JS challenges with whichever runtime is installed.
JS_RUNTIMES = {name: {} for name in ("deno", "node", "bun") if shutil.which(name)}

app = Flask(__name__, static_folder=str(BASE / "static"), static_url_path="")

jobs: dict[str, dict] = {}
jobs_lock = threading.Lock()


# ---------------------------------------------------------------- helpers
def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return (name or "clip")[:120]


def unique_stem(stem: str) -> str:
    candidate, i = stem, 2
    while any(DOWNLOADS.glob(glob_escape(candidate) + ".*")):
        candidate = f"{stem} ({i})"
        i += 1
    return candidate


def glob_escape(s: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def base_opts(fmt: str, quality: str) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "ffmpeg_location": str(FFMPEG.parent),
    }
    if JS_RUNTIMES:
        opts["js_runtimes"] = JS_RUNTIMES
    if fmt == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
    else:
        opts["format"] = "bv*+ba/b"
        sort = ["vcodec:h264", "acodec:aac", "ext:mp4:m4a"]
        if quality and quality != "best":
            sort.insert(0, f"res:{quality}")
        opts["format_sort"] = sort
        opts["merge_output_format"] = "mp4"
    return opts


def set_job(job_id: str, **kw):
    with jobs_lock:
        jobs[job_id].update(kw)


def download_segment(url, start, end, fmt, quality, out_dir: Path, stem: str, job_id: str) -> Path:
    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                set_job(job_id, detail=f"{d.get('downloaded_bytes', 0) / total * 100:.0f}%")
            elif d.get("downloaded_bytes"):
                set_job(job_id, detail=f"{d['downloaded_bytes'] / 1e6:.1f} MB")

    opts = base_opts(fmt, quality)
    opts.update({
        "outtmpl": str(out_dir / f"{stem}.%(ext)s"),
        "download_ranges": download_range_func(None, [(float(start), float(end))]),
        "force_keyframes_at_cuts": True,
        "progress_hooks": [hook],
    })
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    files = [p for p in out_dir.glob(glob_escape(stem) + ".*")
             if not p.name.endswith((".part", ".ytdl")) and ".temp" not in p.name]
    if not files:
        raise RuntimeError("Download finished but no output file was found")
    return max(files, key=lambda p: p.stat().st_mtime)


# ---------------------------------------------------------------- workers
def run_clip_job(job_id, url, clip, fmt, quality):
    try:
        set_job(job_id, status="downloading")
        stem = unique_stem(safe_name(clip["name"]))
        path = download_segment(url, clip["start"], clip["end"], fmt, quality, DOWNLOADS, stem, job_id)
        set_job(job_id, status="done", file=path.name, detail="")
    except Exception as e:  # noqa: BLE001
        set_job(job_id, status="error", detail=str(e))


def run_merge_job(job_id, url, clips, fmt, quality, name):
    work = TMP / job_id
    work.mkdir(parents=True, exist_ok=True)
    try:
        parts = []
        for i, clip in enumerate(clips, 1):
            set_job(job_id, status="downloading", detail=f"part {i}/{len(clips)}")
            parts.append(download_segment(url, clip["start"], clip["end"], fmt, quality,
                                          work, f"part{i:03d}", job_id))
        set_job(job_id, status="merging", detail="joining clips with ffmpeg")
        ext = "mp3" if fmt == "mp3" else "mp4"
        out = DOWNLOADS / f"{unique_stem(safe_name(name))}.{ext}"
        cmd = [str(FFMPEG), "-y"]
        for p in parts:
            cmd += ["-i", str(p)]
        n = len(parts)
        if fmt == "mp3":
            filt = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]"
            cmd += ["-filter_complex", filt, "-map", "[a]", "-b:a", "192k", str(out)]
        else:
            # Normalise every part to one size/fps (letterboxed) so they always join cleanly.
            w, h = {"2160": (3840, 2160), "1440": (2560, 1440), "1080": (1920, 1080),
                    "720": (1280, 720), "480": (854, 480), "360": (640, 360)}.get(quality, (1920, 1080))
            filt = ""
            for i in range(n):
                filt += (f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                         f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{i}];"
                         f"[{i}:a]aresample=48000[a{i}];")
            filt += "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
            cmd += ["-filter_complex", filt, "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if proc.returncode != 0:
            raise RuntimeError("ffmpeg merge failed: " + proc.stderr[-600:])
        set_job(job_id, status="done", file=out.name, detail="")
    except Exception as e:  # noqa: BLE001
        set_job(job_id, status="error", detail=str(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def new_job(label: str) -> str:
    job_id = uuid.uuid4().hex[:10]
    with jobs_lock:
        jobs[job_id] = {"id": job_id, "label": label, "status": "queued",
                        "detail": "", "file": None, "created": time.time()}
    return job_id


def validate_clips(clips):
    out = []
    for c in clips:
        start, end = float(c["start"]), float(c["end"])
        if start < 0 or end <= start:
            raise ValueError(f"Clip '{c.get('name')}' has an invalid range ({start}–{end})")
        out.append({"name": str(c.get("name") or "clip"), "start": start, "end": end})
    if not out:
        raise ValueError("No clips given")
    return out


# ---------------------------------------------------------------- routes
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.post("/api/info")
def info():
    url = (request.json or {}).get("url", "").strip()
    if not url:
        return jsonify(error="No URL"), 400
    opts = base_opts("mp4", "best")
    opts["skip_download"] = True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            data = ydl.extract_info(url, download=False, process=False)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)), 400
    return jsonify(id=data.get("id"), title=data.get("title"),
                   duration=data.get("duration"), uploader=data.get("uploader"),
                   url=data.get("webpage_url") or url)


@app.post("/api/clip")
def clip():
    body = request.json or {}
    try:
        clips = validate_clips(body.get("clips") or [])
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e)), 400
    url, fmt, quality = body.get("url"), body.get("format", "mp4"), body.get("quality", "1080")
    ids = []
    for c in clips:
        job_id = new_job(f"{c['name']} ({fmt})")
        threading.Thread(target=run_clip_job, args=(job_id, url, c, fmt, quality), daemon=True).start()
        ids.append(job_id)
    return jsonify(jobs=ids)


@app.post("/api/merge")
def merge():
    body = request.json or {}
    try:
        clips = validate_clips(body.get("clips") or [])
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e)), 400
    name = body.get("name") or "merged"
    fmt, quality = body.get("format", "mp4"), body.get("quality", "1080")
    job_id = new_job(f"{name} — {len(clips)} clips merged ({fmt})")
    threading.Thread(target=run_merge_job,
                     args=(job_id, body.get("url"), clips, fmt, quality, name), daemon=True).start()
    return jsonify(jobs=[job_id])


@app.get("/api/jobs")
def list_jobs():
    with jobs_lock:
        return jsonify(sorted(jobs.values(), key=lambda j: -j["created"]))


@app.post("/api/jobs/clear")
def clear_jobs():
    with jobs_lock:
        for k in [k for k, j in jobs.items() if j["status"] in ("done", "error")]:
            del jobs[k]
    return jsonify(ok=True)


@app.get("/files/<path:name>")
def files(name):
    if "/" in name or "\\" in name or name.startswith("."):
        abort(404)
    return send_from_directory(DOWNLOADS, name, as_attachment=request.args.get("dl") == "1")


@app.post("/api/open-folder")
def open_folder():
    if os.name == "nt":
        os.startfile(DOWNLOADS)  # noqa: S606
    return jsonify(ok=True, path=str(DOWNLOADS))


if __name__ == "__main__":
    print(f"ffmpeg: {FFMPEG}")
    print(f"JS runtimes for YouTube: {', '.join(JS_RUNTIMES) or 'none (install deno or node)'}")
    print(f"Clips are saved to: {DOWNLOADS}")
    print("Open http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, threaded=True)
