

import os
import re
import uuid
import glob
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from faster_whisper import WhisperModel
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

LANGUAGES = {"Hindi", "English", "Hinglish"}

STYLES = {
    "Classic": ("Arial", 58, "&H00FFFFFF", "&H80000000", 2),
    "Bold": ("Arial", 64, "&H00FFFFFF", "&H00000000", 3),
    "Karaoke": ("Arial", 60, "&H0000FFFF", "&H80000000", 3),
    "Highlight Word": ("Arial", 60, "&H0000FFFF", "&H80000000", 3),
    "Neon": ("Arial", 60, "&H00FF80FF", "&H80000000", 3),
    "Glow": ("Arial", 60, "&H00FFFFFF", "&H80000000", 4),
    "Box Style": ("Arial", 56, "&H00FFFFFF", "&H80000000", 3),
    "Minimal": ("Arial", 48, "&H00FFFFFF", "&H80000000", 1),
    "Gaming": ("Arial", 64, "&H0000FFFF", "&H80000000", 3),
    "Trending Shorts": ("Arial", 62, "&H0000FFFF", "&H80000000", 3),
}

FONTS = {
    "Arial": "Arial",
    "Poppins": "DejaVu Sans",
    "Montserrat": "Liberation Sans",
    "Roboto": "DejaVu Sans",
    "Anton": "DejaVu Sans",
    "Bebas Neue": "Liberation Sans",
    "Oswald": "DejaVu Sans",
    "Impact": "Liberation Sans",
    "Nunito": "DejaVu Sans",
    "Baloo 2": "DejaVu Sans",
}

_whisper_model = None


def get_whisper():
    global _whisper_model
    if _whisper_model is None:
        _whisper_model = WhisperModel(
            "base",
            device="cpu",
            compute_type="int8"
        )
    return _whisper_model


def ass_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02}:{secs:05.2f}"


def ass_escape(text):
    return (
        text.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", r"\N")
    )


def create_ass(source, language, style, font):
    model = get_whisper()

    lang_code = {
        "Hindi": "hi",
        "English": "en",
        "Hinglish": None,
    }[language]

    prompt = None
    if language == "Hinglish":
        prompt = (
            "Write Hindi speech using Roman Hinglish letters, "
            "mix Hindi and English naturally."
        )

    try:
        segments, info = model.transcribe(
            str(source),
            language=lang_code,
            initial_prompt=prompt,
            beam_size=3,
            vad_filter=True
        )

        segments = list(segments)

    except Exception as e:
        raise HTTPException(
            500,
            "Caption generation failed: " + str(e)[:300]
        )

    if not segments:
        raise HTTPException(
            400,
            "No speech detected in this video."
        )

    font_name, size, primary, outline, border = STYLES[style]
    font_name = FONTS[font]

    ass_path = INPUT / f"{uuid.uuid4().hex}.ass"

    header = f"""[Script Info]
Title: VEXRIN AI Captions
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{size},{primary},&H000000FF,{outline},&H80000000,-1,0,{border},3,1,2,60,60,150,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    with ass_path.open("w", encoding="utf-8") as f:
        f.write(header)

        for segment in segments:
            start = ass_time(segment.start)
            end = ass_time(segment.end)
            text = ass_escape(segment.text.strip())

            if text:
                f.write(
                    f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}\n"
                )

    return ass_path


def make_short(source, duration, language, style, font):
    video_id = uuid.uuid4().hex
    result = OUTPUT / f"{video_id}.mp4"

    subtitle_file = create_ass(
        source, language, style, font
    )

    subtitle_path = str(subtitle_file).replace("\\", "/")
    subtitle_path = subtitle_path.replace(":", r"\:")
    subtitle_path = subtitle_path.replace("'", r"\'")

    command = [
        "ffmpeg", "-y",
        "-i", str(source),
        "-t", str(duration),
        "-vf",
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,setsar=1,"
        f"ass='{subtitle_path}'",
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
            timeout=1800
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "Video processing timed out")
    except subprocess.CalledProcessError as e:
        raise HTTPException(
            500,
            "Video processing failed: " +
            (e.stderr or "Unknown error")[-1000:]
        )
    finally:
        if subtitle_file.exists():
            subtitle_file.unlink()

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
<p>Turn your videos into vertical Shorts with AI captions</p>

<h3>Select Duration</h3>
<select id="duration">
<option value="30">30 Seconds</option>
<option value="60" selected>60 Seconds</option>
<option value="90">90 Seconds</option>
</select>

<h3>Caption Language</h3>
<select id="language">
<option>Hindi</option>
<option>English</option>
<option>Hinglish</option>
</select>

<h3>Caption Style</h3>
<select id="style">
<option>Classic</option>
<option>Bold</option>
<option>Karaoke</option>
<option>Highlight Word</option>
<option>Neon</option>
<option>Glow</option>
<option>Box Style</option>
<option>Minimal</option>
<option>Gaming</option>
<option>Trending Shorts</option>
</select>

<h3>Caption Font</h3>
<select id="font">
<option>Arial</option>
<option>Poppins</option>
<option>Montserrat</option>
<option>Roboto</option>
<option>Anton</option>
<option>Bebas Neue</option>
<option>Oswald</option>
<option>Impact</option>
<option>Nunito</option>
<option>Baloo 2</option>
</select>

<hr>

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

<p class="note">
AI captions are generated from detected speech.
Maximum upload size: 500 MB. Output: MP4, 9:16.
</p>
<p id="message">Ready to create your Short.</p>
</div>

<script>
const message = document.getElementById("message");

async function processVideo(url, file) {
    message.textContent =
        "Generating AI captions and processing video. Please wait...";

    const form = new FormData();

    form.append("duration", document.getElementById("duration").value);
    form.append("language", document.getElementById("language").value);
    form.append("style", document.getElementById("style").value);
    form.append("font", document.getElementById("font").value);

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
    duration: int = Form(60),
    language: str = Form("Hindi"),
    style: str = Form("Classic"),
    font: str = Form("Arial")
):
    if duration not in DURATIONS:
        raise HTTPException(400, "Choose 30, 60 or 90 seconds")

    if language not in LANGUAGES:
        raise HTTPException(400, "Invalid caption language")

    if style not in STYLES or font not in FONTS:
        raise HTTPException(400, "Invalid caption style or font")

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
        video_id = make_short(
            source, duration, language, style, font
        )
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
    duration: int = Form(60),
    language: str = Form("Hindi"),
    style: str = Form("Classic"),
    font: str = Form("Arial")
):
    if duration not in DURATIONS:
        raise HTTPException(400, "Choose 30, 60 or 90 seconds")

    if language not in LANGUAGES:
        raise HTTPException(400, "Invalid caption language")

    if style not in STYLES or font not in FONTS:
        raise HTTPException(400, "Invalid caption style or font")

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

        video_id = make_short(
            source, duration, language, style, font
        )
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
