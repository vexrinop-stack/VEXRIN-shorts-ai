

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

app = FastAPI(title="VEXRIN AI Shorts")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>VEXRIN AI</title>
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            body {
                background: #080b16;
                color: white;
                font-family: Arial;
                text-align: center;
                padding: 30px;
            }
            .box {
                max-width: 500px;
                margin: 50px auto;
                padding: 30px;
                background: #171d32;
                border-radius: 20px;
            }
            h1 { color: #a78bfa; font-size: 38px; }
            input, select, button {
                width: 100%;
                padding: 14px;
                margin: 12px 0;
                border-radius: 10px;
                box-sizing: border-box;
            }
            button {
                background: #7c3aed;
                color: white;
                border: none;
                font-size: 17px;
            }
        </style>
    </head>
    <body>
        <div class="box">
            <h1>VEXRIN AI</h1>
            <h3>AI YouTube Shorts Maker</h3>
            <p>Create amazing Shorts with AI</p>
            <input type="url" placeholder="Paste YouTube Video Link">
            <select>
                <option>Hindi</option>
                <option>English</option>
                <option>Hinglish</option>
            </select>
            <button onclick="alert('AI processing will be connected soon!')">
                Generate Shorts
            </button>
        </div>
    </body>
    </html>
    """

@app.get("/health")
def health():
    return {"status": "healthy"}
