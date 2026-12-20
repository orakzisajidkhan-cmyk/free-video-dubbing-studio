#!/usr/bin/env python3
"""Free Video Dubbing Studio builder.

Dub a video from timed translated segments with a local voice.
No API keys: ffmpeg does the timing, mixing and muxing; Piper or
a user-supplied local TTS command speaks each line.
"""
from __future__ import annotations

import argparse
import json
import math
import shlex
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, text=True, capture_output=True)


def probe(path: Path) -> dict:
    out = run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height",
        "-of", "json", str(path),
    ]).stdout
    return json.loads(out)


def duration(path: Path) -> float:
    return float(probe(path)["format"]["duration"])


def atempo_chain(factor: float) -> str:
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    parts.append(f"atempo={factor:.5f}")
    return ",".join(parts)


def load_segments(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    segments = data["segments"] if isinstance(data, dict) else data
    cleaned = []
    for i, seg in enumerate(segments):
        start = float(seg["start"])
        end = float(seg["end"])
        text = str(seg["text"]).strip()
        if end <= start:
            raise ValueError(f"segment {i} ends before it starts")
        if not text:
            raise ValueError(f"segment {i} has empty text")
        cleaned.append({"start": start, "end": end, "text": text})
    cleaned.sort(key=lambda s: s["start"])
    return cleaned


def srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(segments: list[dict], path: Path) -> None:
    blocks = []
    for i, seg in enumerate(segments, 1):
        blocks.append(
            f"{i}\n{srt_time(seg['start'])} --> {srt_time(seg['end'])}\n{seg['text']}\n"
        )
    path.write_text("\n".join(blocks), encoding="utf-8")


class PiperSpeaker:
    def __init__(self, model: Path, length_scale: float) -> None:
        try:
            from piper import PiperVoice, SynthesisConfig
        except ImportError as exc:
            raise SystemExit(
                "Piper is not installed. Run: pip install piper-tts"
            ) from exc
        if not model.exists():
            raise SystemExit(f"Piper model not found: {model}")
        config = Path(str(model) + ".json")
        self.voice = PiperVoice.load(
            str(model), config_path=str(config) if config.exists() else None
        )
        self.syn_config = (
            SynthesisConfig(length_scale=length_scale)
            if length_scale != 1.0 else None
        )
        self.sample_rate = int(self.voice.config.sample_rate)

    def speak(self, text: str, out: Path) -> None:
        chunks = [
            c.audio_int16_bytes
            for c in self.voice.synthesize(text, syn_config=self.syn_config)
        ]
        if not chunks:
            raise RuntimeError(f"Piper produced no audio for: {text[:60]}")
        with wave.open(str(out), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.sample_rate)
            wav.writeframes(b"".join(chunks))


def speak_segment(args, speaker, text: str, out: Path, index: int) -> None:
    if speaker is not None:
        speaker.speak(text, out)
        return
    if args.tts_command:
        cmd = [
            part.replace("{text}", text).replace("{out}", str(out))
            for part in shlex.split(args.tts_command)
        ]
        run(cmd)
        if not out.exists():
            raise RuntimeError(f"TTS command did not create {out}")
        return
    if args.tts == "tone":
        freq = 320 + (index % 8) * 40
        run([
            "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
            "-i", f"sine=frequency={freq}:sample_rate=24000",
            "-t", "1.2", "-ac", "1", str(out),
        ])
        return
    run([
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
        "-i", "anullsrc=channel_layout=mono:sample_rate=24000",
        "-t", "0.5", "-ac", "1", str(out),
    ])


def fit_segment(raw: Path, target: float, out: Path, max_speed: float) -> dict:
    raw_duration = duration(raw)
    factor = raw_duration / target if target else 1.0
    applied = min(max(factor, 0.75), max_speed)
    filters = []
    if abs(applied - 1.0) > 0.01:
        filters.append(atempo_chain(applied))
    filters += [
        "aresample=24000",
        f"apad=whole_dur={target:.3f}",
        f"atrim=0:{target:.3f}",
        "asetpts=N/SR/TB",
    ]
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(raw),
        "-af", ",".join(filters), "-ac", "1", "-ar", "24000", str(out),
    ])
    return {
        "raw_seconds": round(raw_duration, 3),
        "target_seconds": round(target, 3),
        "speed_factor": round(factor, 3),
        "applied_speed": round(applied, 3),
        "rushed": factor > 1.35,
        "trimmed": factor > max_speed,
    }


def build_dub_track(fitted: list[Path], segments: list[dict],
                    total: float, out: Path) -> None:
    inputs: list[str] = []
    filters = [f"anullsrc=channel_layout=mono:sample_rate=24000,atrim=0:{total:.3f}[base]"]
    labels = ["[base]"]
    for i, (path, seg) in enumerate(zip(fitted, segments)):
        inputs += ["-i", str(path)]
        delay_ms = int(round(seg["start"] * 1000))
        filters.append(f"[{i}:a]adelay={delay_ms}:all=1[s{i}]")
        labels.append(f"[s{i}]")
    filters.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0,"
        + f"atrim=0:{total:.3f},asetpts=N/SR/TB[dub]"
    )
    run([
        "ffmpeg", "-y", "-v", "error", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[dub]", "-ac", "1", "-ar", "24000", str(out),
    ])


def mux(video: Path, dub: Path, out: Path, keep_original_db: float | None,
        srt: Path | None, total: float) -> None:
    info = probe(video)
    has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(dub)]
    if keep_original_db is not None and has_audio:
        cmd += [
            "-filter_complex",
            f"[0:a]volume={keep_original_db}dB[orig];"
            "[orig][1:a]amix=inputs=2:duration=first:dropout_transition=0[aout]",
            "-map", "0:v:0", "-map", "[aout]",
        ]
    else:
        cmd += ["-map", "0:v:0", "-map", "1:a:0"]
    if srt is not None:
        escaped = str(srt).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        cmd += ["-vf", f"subtitles='{escaped}'", "-c:v", "libx264", "-preset", "medium"]
    else:
        cmd += ["-c:v", "copy"]
    cmd += [
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-t", f"{total:.3f}", "-movflags", "+faststart", str(out),
    ]
    run(cmd)


def main() -> int:
    parser = argparse.ArgumentParser(description="Dub a video with a local voice.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--segments", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--piper-model", type=Path)
    parser.add_argument("--piper-length-scale", type=float, default=1.0)
    parser.add_argument("--tts-command", help="Template with {text} and {out}")
    parser.add_argument("--tts", choices=["silent", "tone"], default="silent",
                        help="Fallback when no voice is configured")
    parser.add_argument("--keep-original-db", type=float,
                        help="Keep original audio at this level, e.g. -18")
    parser.add_argument("--max-speed", type=float, default=1.6)
    parser.add_argument("--burn-captions", action="store_true")
    args = parser.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} is required but was not found on PATH")
    if not args.video.exists():
        raise SystemExit(f"Video not found: {args.video}")
    if not args.segments.exists():
        raise SystemExit(f"Segments file not found: {args.segments}")

    segments = load_segments(args.segments)
    total = duration(args.video)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    srt_path = args.out.with_suffix(".srt")
    report_path = args.out.with_suffix(".report.json")
    write_srt(segments, srt_path)

    speaker = None
    if args.piper_model:
        speaker = PiperSpeaker(args.piper_model, args.piper_length_scale)

    report_segments = []
    with tempfile.TemporaryDirectory(prefix="free-dubbing-") as tmp:
        work = Path(tmp)
        fitted = []
        for i, seg in enumerate(segments):
            raw = work / f"raw-{i:04d}.wav"
            fit = work / f"fit-{i:04d}.wav"
            speak_segment(args, speaker, seg["text"], raw, i)
            stats = fit_segment(raw, seg["end"] - seg["start"], fit, args.max_speed)
            fitted.append(fit)
            report_segments.append({**seg, **stats})
        dub_track = work / "dub.wav"
        build_dub_track(fitted, segments, total, dub_track)
        mux(
            args.video, dub_track, args.out, args.keep_original_db,
            srt_path if args.burn_captions else None, total,
        )

    info = probe(args.out)
    video_stream = next(
        (s for s in info.get("streams", []) if s.get("codec_type") == "video"), {}
    )
    summary = {
        "output": str(args.out),
        "captions": str(srt_path),
        "report": str(report_path),
        "duration_seconds": round(float(info["format"]["duration"]), 3),
        "source_duration_seconds": round(total, 3),
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "segments": len(segments),
        "rushed_segments": sum(1 for s in report_segments if s["rushed"]),
        "voice": "piper" if speaker else ("command" if args.tts_command else args.tts),
    }
    report_path.write_text(
        json.dumps({**summary, "segment_details": report_segments}, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
