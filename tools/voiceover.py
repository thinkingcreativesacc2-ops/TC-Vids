#!/usr/bin/env python3
"""Generate a voiceover MP3 with ElevenLabs.

Usage:
  python3 tools/voiceover.py "Text to speak" -o out/voice.mp3
  python3 tools/voiceover.py -f script.txt -o out/voice.mp3 --voice Sarah
  python3 tools/voiceover.py --list-voices

The API key is read from ELEVENLABS_API_KEY. In the Claude cloud environment
the network proxy injects the real key, so any placeholder value works there.
"""
import argparse, json, os, sys, urllib.request

API = "https://api.elevenlabs.io/v1"
DEFAULT_VOICE = "JBFqnCBsd6RMkjVDRZzb"  # George - warm storyteller
DEFAULT_MODEL = "eleven_multilingual_v2"


def _req(path, data=None):
    key = os.environ.get("ELEVENLABS_API_KEY", "proxy-injected")
    headers = {"xi-api-key": key}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    r = urllib.request.Request(API + path, data=body, headers=headers,
                               method="POST" if body else "GET")
    with urllib.request.urlopen(r) as resp:
        return resp.read()


def voices():
    return json.loads(_req("/voices"))["voices"]


def resolve_voice(name_or_id):
    for v in voices():
        if name_or_id in (v["voice_id"], v["name"]) or \
           v["name"].lower().startswith(name_or_id.lower()):
            return v["voice_id"]
    return name_or_id


def main():
    p = argparse.ArgumentParser()
    p.add_argument("text", nargs="?")
    p.add_argument("-f", "--file", help="read text from a file")
    p.add_argument("-o", "--out", default="out/voice.mp3")
    p.add_argument("--voice", default=DEFAULT_VOICE, help="voice name or id")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--stability", type=float, default=0.5)
    p.add_argument("--similarity", type=float, default=0.75)
    p.add_argument("--list-voices", action="store_true")
    a = p.parse_args()

    if a.list_voices:
        for v in voices():
            print(f"{v['voice_id']}  {v['name']}")
        return

    text = open(a.file).read() if a.file else a.text
    if not text:
        sys.exit("Give text or -f FILE")

    voice_id = resolve_voice(a.voice)
    audio = _req(f"/text-to-speech/{voice_id}?output_format=mp3_44100_128", {
        "text": text,
        "model_id": a.model,
        "voice_settings": {"stability": a.stability,
                           "similarity_boost": a.similarity},
    })
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(audio)
    print(f"Saved {a.out} ({len(audio)//1024} KB)")


if __name__ == "__main__":
    main()
