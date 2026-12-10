#!/bin/bash
# Puts the POC film together from its three recorded parts.
#
#   tools/video/build_film.sh <work folder> <film.mp4>
#
# The work folder holds what the other scripts wrote:
#   intro/  outro/   frames from render_scenes.mjs (title and steps; results, times, close)
#   app/  app.txt    frames from record_film.mjs, with how long each one is shown
# The parts are joined with a half-second fade. 1920 x 1080, 25 frames a second, no sound.
set -euo pipefail
WORK="$(cd "$1" && pwd)"
FILM="$2"
ENCODE=(-c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -r 25)
cd "$WORK"

ffmpeg -nostdin -v error -y -framerate 25 -i intro/f%06d.jpg "${ENCODE[@]}" intro.mp4
ffmpeg -nostdin -v error -y -f concat -safe 0 -i app.txt -vf "fps=25,scale=1920:1080:flags=lanczos" "${ENCODE[@]}" app.mp4
ffmpeg -nostdin -v error -y -framerate 25 -i outro/f%06d.jpg "${ENCODE[@]}" outro.mp4

length() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
FADE=0.5
first="$(length intro.mp4)"
second="$(length app.mp4)"
at_one="$(echo "$first - $FADE" | bc -l)"
at_two="$(echo "$first + $second - 2 * $FADE" | bc -l)"
ffmpeg -nostdin -v error -y -i intro.mp4 -i app.mp4 -i outro.mp4 -filter_complex \
  "[0:v][1:v]xfade=transition=fade:duration=$FADE:offset=$at_one[a];[a][2:v]xfade=transition=fade:duration=$FADE:offset=$at_two,fade=t=in:st=0:d=0.6,format=yuv420p[v]" \
  -map "[v]" -c:v libx264 -preset slow -crf 17 -r 25 -movflags +faststart "$FILM"
echo "film: $FILM, $(length "$FILM") s"
