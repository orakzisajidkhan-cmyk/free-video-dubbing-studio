---
name: free-video-dubbing-studio
description: Dub a video into another language for free with local tools, no API keys and no credits. Takes a video plus timed translated segments, synthesizes each line with a local Piper voice or a custom TTS command, time-fits every line to its slot, mixes or replaces the original audio, writes matching SRT captions, and verifies the finished file. Use for "dub this video", "translate the voice", multi-language Shorts, explainers and story videos that need a new narration track.
---

# Free video dubbing studio

One video and one timed translation become a dubbed video with a
matching caption file. Everything runs locally with ffmpeg and a
local voice.

## Know the limits first

- This skill does not invent the translation. Prepare timed
  segments first: transcribe the source, translate each line, and
  keep the same start and end times. Shorter translated lines dub
  better than long ones.
- Lip-sync is timing sync, not mouth-shape sync. Lines are fitted
  to their slots, but faces will not match the new language.
- A line that needs more than about 1.35x speed will sound rushed.
  Shorten the translation instead of forcing it.
- Keep the clean original video. Dubbing replaces or ducks the
  original audio in the output file only.

## Prepare the segments

Create a JSON file like `examples/hello/segments.json`:

```json
[
  {"start": 0.0, "end": 2.4, "text": "Translated line one."},
  {"start": 2.6, "end": 5.0, "text": "Translated line two."}
]
```

Use one speaker per line, natural spoken wording, and the same
meaning as the source. Do not add facts, names or jokes that were
not in the original.

## Dub the video

- Install ffmpeg and ffprobe. For the built-in voice route,
  install Piper with `pip install piper-tts` and download a Piper
  voice model for the target language.
- Run the builder from the skill folder:

```bash
python3 scripts/dub.py input.mp4 --segments segments.json \
  --piper-model voices/es_MX-ald-medium.onnx --out dubbed.mp4
```

- Use `--keep-original-db -18` to keep the original sound quietly
  under the dub for music and ambience. Omit it to replace the
  original audio completely.
- Use `--tts-command` when another local voice tool should speak
  each line. The command template may use `{text}` and `{out}`.
- Add `--burn-captions` only when captions must be burned into
  the picture. The matching `.srt` file is written either way.
- Read the JSON summary the builder prints. It reports the real
  duration, resolution, segment count and every line that needed
  heavy time-fitting.

## Verify before delivery

- Confirm the printed duration matches the input video. The dub
  track is built to the full video length, never shorter.
- Listen to the start, middle and end. Lines must land in their
  slots, stay understandable, and not clip or overlap.
- Check the SRT against the dubbed audio, not only against the
  source transcript.
- Fix long translations and rebuild when a line is rushed. Do
  not hide a timing problem by stretching the whole video.

## Requirements

- Python 3.10 or newer, ffmpeg and ffprobe.
- Piper route: `piper-tts` plus a downloaded Piper voice model.
- No API keys, no accounts, no GPU.
- Run the example in `examples/hello` to confirm the setup.
