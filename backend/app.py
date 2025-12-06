from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os, time, subprocess, signal
from typing import Literal
import threading
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

app = FastAPI()

# CORS যোগ করুন
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Production এ নির্দিষ্ট origin ব্যবহার করুন
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_FOLDER = "./uploads"
STREAM_FOLDER = "./streams"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(STREAM_FOLDER, exist_ok=True)

# Process management
stream_processes = {}
record_processes = {}

class StreamCmd(BaseModel):
    zoom: Literal["1x","3x","5x","wide","tele3x","tele5x"]

def cleanup_streams():
    """Clean up old .ts files"""
    for file in os.listdir(STREAM_FOLDER):
        if file.endswith('.ts'):
            try:
                os.remove(os.path.join(STREAM_FOLDER, file))
            except:
                pass

@app.on_event("startup")
def startup_event():
    cleanup_streams()

@app.post("/api/stream/set_source")
async def set_source(cmd: StreamCmd):
    selected = cmd.zoom
    
    # Stop all previous streams
    for z, proc in list(stream_processes.items()):
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except:
                proc.kill()
            del stream_processes[z]
    
    # Clean up old stream files
    cleanup_streams()
    time.sleep(0.5)  # Give time for cleanup
    
    # Start new HLS stream
    stream_name = f"{selected}"
    m3u8_path = os.path.join(STREAM_FOLDER, f"{stream_name}.m3u8")
    
    # Remove existing m3u8 file
    if os.path.exists(m3u8_path):
        os.remove(m3u8_path)
    
    # FFmpeg command for HLS streaming
    # আপনি চাইলে MJPEG স্ট্রিমিংও করতে পারেন - কম লেটেন্সির জন্য ভাল
    cmd_ffmpeg = [
        "ffmpeg",
        "-f", "v4l2",
        "-input_format", "mjpeg",  # USB ক্যামেরার জন্য সাধারণত mjpeg ভাল কাজ করে
        "-framerate", "30",
        "-video_size", "1280x720",
        "-i", "/dev/video0",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "zerolatency",
        "-g", "30",
        "-f", "hls",
        "-hls_time", "1",  # খন্ডের দৈর্ঘ্য 1 সেকেন্ড
        "-hls_list_size", "3",
        "-hls_flags", "delete_segments+append_list",
        m3u8_path
    ]
    
    print(f"Starting stream for {selected}: {' '.join(cmd_ffmpeg)}")
    
    proc = subprocess.Popen(
        cmd_ffmpeg,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    stream_processes[selected] = proc
    
    # Wait a moment for stream to start
    time.sleep(1)
    
    return {
        "success": True, 
        "message": f"Switched to {selected} stream", 
        "stream_url": f"/streams/{stream_name}.m3u8"
    }

# Alternative: MJPEG endpoint for lower latency
@app.get("/api/stream/mjpeg/{zoom}")
async def stream_mjpeg(zoom: str):
    # MJPEG স্ট্রিম তৈরি করবে - React Native এর জন্য সহজ
    # এটা কম লেটেন্সির জন্য ভাল
    
    # এই ফাংশনে আপনাকে MJPEG স্ট্রিম তৈরি করতে হবে
    pass

@app.get("/streams/{filename}")
async def get_stream_file(filename: str):
    filepath = os.path.join(STREAM_FOLDER, filename)
    if os.path.exists(filepath):
        return FileResponse(filepath, media_type="application/vnd.apple.mpegurl" if filename.endswith('.m3u8') else "video/MP2T")
    raise HTTPException(status_code=404, detail="File not found")

# ... বাকি API endpoints অপরিবর্তিত রাখুন ...

# Serve static files
app.mount("/streams", StaticFiles(directory=STREAM_FOLDER), name="streams")
app.mount("/uploads", StaticFiles(directory=UPLOAD_FOLDER), name="uploads")

@app.get("/")
async def home():
    return {"message": "FastAPI server with live stream & recording is running"}