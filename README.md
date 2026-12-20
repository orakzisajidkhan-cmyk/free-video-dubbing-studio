# Free Video Dubbing Studio

Dub a video into another language. No API keys, no credits.
Everything runs locally with ffmpeg and a local voice.

Give it a video and a JSON file of timed translated lines. It
synthesizes each line, fits it to its time slot, mixes or
replaces the original audio, writes matching SRT captions, and
prints the real duration and resolution read back from the
finished file.

This skill does not invent the translation. Transcribe the
source, translate each line, keep the same timings, and keep the
wording short enough to speak in the slot. Lip-sync is timing
sync, not mouth-shape sync.

## Install

Copy this folder into your agent skills folder, for example:

```bash
git clone https://github.com/orakzisajidkhan-cmyk/free-video-dubbing-studio ~/.claude/skills/free-video-dubbing-studio
```

Install the voice route:

```bash
pip install piper-tts
```

Download a Piper voice model for your target language, then pass
its `.onnx` file with `--piper-model`.

## Use

Segments file:

```json
[
  {"start": 0.0, "end": 2.4, "text": "Translated line one."},
  {"start": 2.6, "end": 5.0, "text": "Translated line two."}
]
```

Dub with a local Piper voice:

```bash
python3 scripts/dub.py input.mp4 --segments segments.json \
  --piper-model voices/es_MX-ald-medium.onnx --out dubbed.mp4
```

Keep music and ambience quietly under the dub:

```bash
python3 scripts/dub.py input.mp4 --segments segments.json \
  --piper-model voices/es_MX-ald-medium.onnx \
  --keep-original-db -18 --out dubbed.mp4
```

Use another local TTS command instead of Piper:

```bash
python3 scripts/dub.py input.mp4 --segments segments.json \
  --tts-command "my-tts --text {text} --out {out}" --out dubbed.mp4
```

Outputs: the dubbed MP4, a matching `.srt` caption file, and a
`.report.json` file listing every segment and its time-fit
factor. Add `--burn-captions` to burn the captions into the
picture as well.

## Example

```bash
cd examples/hello
python3 make_sample.py
python3 ../../scripts/dub.py sample.mp4 --segments segments.json \
  --piper-model /path/to/voice.onnx --out dubbed.mp4
```

## Requirements

Python 3.10 or newer, ffmpeg and ffprobe. Piper route also needs
`piper-tts` and a downloaded Piper voice model. No API keys, no
accounts, no GPU. Works on Windows, macOS and Linux.

## Licence

MIT. See `LICENSE`.
