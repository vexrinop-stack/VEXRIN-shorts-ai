import os
import re
import uuid
import glob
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
DURATIONS = {30, 60, 90}


def make_short(source, duration):
    video_id = uuid.uuid4().hex
    result = OUTPUT / f"{video_id}.mp4"

    command = [
        "ffmpeg", "-y", "-i", str(source),
        "-t", str(duration),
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
            command, check=True, capture_output=True,
            text=True, timeout=900
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "Video processing timed out")
    except subprocess.CalledProcessError as e:
        raise HTTPException(
            500, "Video processing failed: " +
            (e.stderr or "Unknown error")[-1000:]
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
<title>VEXRIN AI Shorts</title>
<style>
*{box-sizing:border-box}
body{background:#080b16;color:white;font-family:Arial;margin:0;padding:18px;text-align:center}
.box{max-width:520px;margin:25px auto;padding:24px;background:#171d32;border:1px solid #343c58;border-radius:20px}
h1{font-size:38px;color:#a78bfa}
input,button,select{width:100%;padding:14px;margin:10px 0;border-radius:10px;font-size:16px}
input,select{background:#080b16;color:white;border:1px solid #555}
button{background:linear-gradient(90deg,#7c3aed,#2563eb);color:white;border:0;font-weight:bold}
button:disabled{opacity:.5}
#message{color:#c4b5fd;overflow-wrap:anywhere}
a{color:#a78bfa}
hr{border:1px solid #343c58;margin:25px 0}
.note{color:#aaa;font-size:13px}
</style>
</head>
<body>
<div class="box">
<h1>VEXRIN AI</h1>
<h3>AI YouTube Shorts Maker</h3>
<p>Turn your videos into vertical Shorts</p>

<h3>Select Duration</h3>
<select id="duration">
<option value="30">30 Seconds</option>
<option value="60" selected>60 Seconds</option>
<option value="90">90 Seconds</option>
</select>

<h3>YouTube Video Link</h3>
<form id="youtubeForm">
<input id="url" type="url" placeholder="Paste YouTube link" required>
<button id="youtubeBtn">Create Short from YouTube</button>
</form>

<hr>

<h3>Upload Video from Mobile</h3>
<form id="uploadForm">
<input id="video" type="file" accept="video/*" required>
<button id="uploadBtn">Upload and Create Short</button>
</form>

<hr>

<h3>Caption Settings</h3>
<p class="note">Caption generation is coming in a future update. These settings are not active yet.</p>

<select disabled>
<option>Hindi</option>
<option>English</option>
<option>Hinglish</option>
</select>

<select disabled>
<option>10 Caption Styles (Coming Soon)</option>
<option>Classic</option><option>Bold</option>
<option>Karaoke</option><option>Highlight Word</option>
<option>Neon</option><option>Glow</option>
<option>Box Style</option><option>Minimal</option>
<option>Gaming</option><option>Trending Shorts</option>
</select>

<select disabled>
<option>10 Fonts (Coming Soon)</option>
<option>Arial</option><option>Poppins</option>
<option>Montserrat</option><option>Roboto</option>
<option>Anton</option><option>Bebas Neue</option>
<option>Oswald</option><option>Impact</option>
<option>Nunito</option><option>Baloo 2</option>
</select>

<p id="message">Maximum upload size: 500 MB. Output: MP4, 9:16.</p>
</div>

<script>
const message = document.getElementById("message");

async function processVideo(url, file) {
    message.textContent = "Processing video... Please wait.";

    const form = new FormData();
    form.append("duration", document.getElementById("duration").value);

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

        const text = await response.text();
        let data;

        try {
            data = JSON.parse(text);
        } catch {
            throw new Error("Invalid server response. Check Render Logs.");
        }

        if (!response.ok) {
            throw new Error(data.detail || "Processing failed");
        }

        if (!data.download_url) {
            throw new Error("Download link not received");
        }

        message.textContent = "Your Short is ready! ";

        const link = document.createElement("a");
        link.href = data.download_url;
        link.textContent = "Download MP4";
        link.download = "VEXRIN-Short.mp4";
        message.appendChild(link);

    } catch (error) {
        message.textContent = "Error: " + error.message;
    }
}

document.getElementById("youtubeForm").onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("youtubeBtn");
    btn.disabled = true;
    try {
        await processVideo(document.getElementById("url").value, null);
    } finally {
        btn.disabled = false;
    }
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
    try {
        await processVideo(null, file);
    } finally {
        btn.disabled = false;
    }
};
</script>
</body>
</html>
"""


@app.post("/api/youtube")
def youtube_short(
    url: str = Form(...),
    duration: int = Form(60)
):
    if duration not in DURATIONS:
        raise HTTPException(400, "Choose 30, 60 or 90 seconds")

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
        video_id = make_short(source, duration)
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
async def upload_short(
    video: UploadFile = File(...),
    duration: int = Form(60)
):
    if duration not in DURATIONS:
        raise HTTPException(400, "Choose 30, 60 or 90 seconds")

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

        video_id = make_short(source, duration)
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
    

