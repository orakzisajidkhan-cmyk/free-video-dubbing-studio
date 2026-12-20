#!/usr/bin/env python3
"""Create a small sample video for Free Video Dubbing Studio."""
import subprocess
from pathlib import Path

out = Path(__file__).with_name("sample.mp4")
subprocess.run([
    "ffmpeg", "-y", "-v", "error",
    "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=6",
    "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=6",
    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
    "-c:a", "aac", str(out),
], check=True)
print(out)
