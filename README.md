# TC-Vids

Video tooling for Thinking Creatives, with ElevenLabs voiceovers.

## Voiceover
```bash
python3 tools/voiceover.py "Welcome to Thinking Creatives." -o out/voice.mp3
python3 tools/voiceover.py -f script.txt -o out/voice.mp3 --voice Sarah
python3 tools/voiceover.py --list-voices
```
Needs `ELEVENLABS_API_KEY`. In the Claude cloud environment the key is injected
by the network proxy, so no variable is needed there.

## Video
```bash
tools/make_video.sh cover.png out/voice.mp3 out/video.mp4            # 16:9
tools/make_video.sh cover.png out/voice.mp3 out/reel.mp4 1080x1920   # vertical
```
Requires `ffmpeg`.
