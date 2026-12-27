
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

        const text = await response.text();
        let data;

        try {
            data = JSON.parse(text);
        } catch {
            throw new Error(
                "Server returned an empty or invalid response. Please check Render Logs."
            );
        }

        if (!response.ok) {
            throw new Error(data.detail || "Processing failed");
        }

        if (!data.download_url) {
            throw new Error("Download link not received");
        }

        message.innerHTML =
            'Your Short is ready! <a href="' +
            data.download_url +
            '">Download MP4</a>';

    } catch (error) {
        message.textContent = "Error: " + error.message;
    }
}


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
        "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/bes

