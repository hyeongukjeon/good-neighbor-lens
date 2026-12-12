#!/usr/bin/env bash
# Render every shot (frames + anchors.json). Usage: tools/film/render_all.sh [shot ...]
set -e
cd "$(dirname "$0")/../.."
BL="${BLENDER:-/c/Program Files/Blender Foundation/Blender 5.1/blender.exe}"
shots=("$@")
[ ${#shots[@]} -eq 0 ] && shots=($(ls outputs/film/shots))
for s in "${shots[@]}"; do
  echo "== $s $(date +%T)"
  "$BL" -b --factory-startup -P tools/film/city.py -- "outputs/film/shots/$s/spec.json" "outputs/film/shots/$s" 2>&1 | grep -E "Error|Traceback" || true
  ffmpeg -v error -y -framerate 30 -i "outputs/film/shots/$s/f_%04d.png" -c:v libx264 -crf 14 -preset slow -pix_fmt yuv420p "outputs/film/shots/$s/clip.mp4"
  echo "   done $(ls outputs/film/shots/$s/f_*.png | wc -l) frames"
done
echo "ALL DONE $(date +%T)"
