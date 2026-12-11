#!/usr/bin/env bash
# Combine a still image (or a video clip) with a voiceover into an MP4.
# Usage: tools/make_video.sh visual.(png|jpg|mp4) voice.mp3 out/video.mp4 [1080x1920]
set -euo pipefail
visual="$1"; audio="$2"; out="$3"; size="${4:-1920x1080}"
w="${size%x*}"; h="${size#*x}"
mkdir -p "$(dirname "$out")"
vf="scale=${w}:${h}:force_original_aspect_ratio=decrease,pad=${w}:${h}:(ow-iw)/2:(oh-ih)/2,format=yuv420p"
case "$visual" in
  *.png|*.jpg|*.jpeg)
    ffmpeg -y -loop 1 -i "$visual" -i "$audio" -vf "$vf" -c:v libx264 -tune stillimage \
      -c:a aac -b:a 192k -shortest "$out" ;;
  *)
    ffmpeg -y -stream_loop -1 -i "$visual" -i "$audio" -vf "$vf" -map 0:v -map 1:a \
      -c:v libx264 -c:a aac -b:a 192k -shortest "$out" ;;
esac
echo "Saved $out"
