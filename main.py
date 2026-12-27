
import os
import re
import uuid
import glob
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse

app = FastAPI(title="VEXRIN AI Shorts")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE = Path("/tmp/vexrin_ai")
INPUT = BASE / "input"
OUTPUT = BASE / "output"

INPUT.mkdir(parents=True, exist_ok=True)
OUTPUT.mkdir(parents=True, exist_ok=True)

MAX_SIZE = 500 * 1024 * 1024
ALLOWED = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def make_short(source):
    video_id = uuid.uuid4().hex
    result = OUTPUT / f"{video_id}.mp4"

    command = [
        "ffmpeg", "-y",
        "-i", str(source),
        "-t", "60",
        "-vf",
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,setsar=1",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(result)
    ]

    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=900
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "Video processing timed out")
    except subprocess.CalledProcessError as e:
        raise HTTPException(
            500, "Video processing failed: " + e.stderr[-1000:]
        )

    if not result.exists() or result.stat().st_size == 0:
        raise HTTPException(500, "Video output was not created")

    return video_id


@app.get("/", response_class=HTMLResponse)
def home():
    return """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VEXRIN AI</title>
<style>
*{box-sizing:border-box}
body{
background:#080b16;color:white;font-family:Arial;
margin:0;padding:20px;text-align:center
}
.box{
max-width:520px;margin:35px auto;padding:25px;
background:#171d32;border:1px solid #343c58;
border-radius:20px
}
h1{font-size:38px;color:#a78bfa}
input,button{
width:100%;padding:14px;margin:12px 0;
border-radius:10px;font-size:16px
}
input{background:#080b16;color:white;border:1px solid #555}
button{
background:linear-gradient(90deg,#7c3aed,#2563eb);
color:white;border:0;font-weight:bold
}
button:disabled{opacity:.5}
#message{color:#c4b5fd;overflow-wrap:anywhere}
a{color:#a78bfa}
</style>
</head>
<body>
<div class="box">
<h1>VEXRIN AI</h1>
<h3>AI YouTube Shorts Maker</h3>
<p>Turn your videos into vertical Shorts</p>

<h3>YouTube Video Link</h3>
<form id="youtubeForm">
<input id="url" type="url" placeholder="Paste YouTube link" required>
<button id="youtubeBtn">Create Short from YouTube</button>
</form>

<hr>

<h3>Upload Video from Mobile</h3>
<form id="uploadForm">
<input id="video" type="file"
accept="video/mp4,video/quicktime,video/x-matroska,video/webm"
required>
<button id="uploadBtn">Upload and Create Short</button>
</form>

<p id="message">Maximum upload size: 500 MB. Output: MP4, 9:16.</p>
</div>

<script>
const message = document.getElementById("message");

async function processVideo(url, file) {
    message.textContent = "Processing video... Please wait.";
    const form = new FormData();

    let endpoint;
    if (file) {
        form.append("video", file);
        endpoint = "/api/upload";
    } else {
        form.append("url", url);
        endpoint = "/api/youtube";
    }

    try {
        const response = await fetch(endpoint, {
            method: "POST",
            body: form
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Processing failed");
        }

        message.innerHTML =
            'Your Short is ready! <a href="' +
            data.download_url +
            '">Download MP4</a>';
    } catch (error) {
        message.textContent = "Error: " + error.message;
    }
}

document.getElementById("youtubeForm").onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("youtubeBtn");
    btn.disabled = true;
    await processVideo(document.getElementById("url").value, null);
    btn.disabled = false;
};

document.getElementById("uploadForm").onsubmit = async (e) => {
    e.preventDefault();
    const file = document.getElementById("video").files[0];

    if (!file) return;
    if (file.size > 500 * 1024 * 1024) {
        message.textContent = "Video must be smaller than 500 MB.";
        return;
    }

    const btn = document.getElementById("uploadBtn");
    btn.disabled = true;
    await processVideo(null, file);
    btn.disabled = false;
};
</script>
</body>
</html>
"""


@app.post("/api/youtube")
def youtube_short(url: str = Form(...)):
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()

    if host not in {
        "youtube.com", "www.youtube.com",
        "m.youtube.com", "youtu.be",
        "www.youtube-nocookie.com"
    }:
        raise HTTPException(400, "Please enter a valid YouTube URL")

    job = uuid.uuid4().hex
    template = str(INPUT / f"{job}.%(ext)s")

    options = {
        "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "outtmpl": template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "max_filesize": MAX_SIZE,
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url.strip()])
    except Exception as e:
        raise HTTPException(400, "YouTube download failed: " + str(e)[:300])

    files = glob.glob(str(INPUT / f"{job}.*"))
    files = [f for f in files if not f.endswith(".part")]

    if not files:
        raise HTTPException(500, "Downloaded video not found")

    source = Path(files[0])

    try:
        video_id = make_short(source)
    finally:
        for f in files:
            try:
                os.remove(f)
            except OSError:
                pass

    return {
        "status": "success",
        "download_url": f"/download/{video_id}"
    }


@app.post("/api/upload")
async def upload_short(video: UploadFile = File(...)):
    suffix = Path(video.filename or "").suffix.lower()

    if suffix not in ALLOWED:
        raise HTTPException(400, "Unsupported video format")

    job = uuid.uuid4().hex
    source = INPUT / f"{job}{suffix}"

    size = 0
    try:
        with source.open("wb") as out:
            while True:
                chunk = await video.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_SIZE:
                    raise HTTPException(413, "Video exceeds 500 MB")
                out.write(chunk)

        video_id = make_short(source)
    finally:
        await video.close()
        if source.exists():
            source.unlink()

    return {
        "status": "success",
        "download_url": f"/download/{video_id}"
    }


@app.get("/download/{video_id}")
def download_short(video_id: str):
    if not re.fullmatch(r"[a-f0-9]{32}", video_id):
        raise HTTPException(400, "Invalid download ID")

    path = OUTPUT / f"{video_id}.mp4"

    if not path.exists():
        raise HTTPException(404, "Video not found. Please create it again.")

    return FileResponse(
        path,
        media_type="video/mp4",
        filename="VEXRIN-Short.mp4"
    )


@app.get("/health")
def health():
    return {"status": "healthy"}

