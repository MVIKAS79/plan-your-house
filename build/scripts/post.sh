#!/bin/zsh
# Composites the RGBA hero frames over the ivory page, encodes the mp4s, finishes the stills and makes contact sheets.
#   scripts/post.sh [hero|walk|stills|all]
B="${0:A:h:h}"; cd "$B"; IV=0xF6F0E6; what=${1:-all}
if [[ $what == hero || $what == all ]]; then
  ffmpeg -v error -y -framerate 30 -start_number 1 -i hero/rgba/hero_%04d.png -f lavfi -i "color=${IV}:size=1080x1920:r=30" -filter_complex "[1][0]overlay=shortest=1:format=auto,format=rgb24" -start_number 1 hero/hero_%04d.png
  ffmpeg -v error -y -framerate 30 -start_number 1 -i hero/hero_%04d.png -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -vf "scale=out_color_matrix=bt709:out_range=tv" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart hero/hero.mp4
  ffmpeg -v error -y -start_number 1 -i hero/hero_%04d.png -vf "select='not(mod(n\,14))',scale=360:640,tile=5x3" -frames:v 1 -q:v 2 sheets/hero_contact.jpg
fi
if [[ $what == walk || $what == all ]]; then
  ffmpeg -v error -y -framerate 30 -start_number 1 -i walk/frames/walk_%04d.png -vf format=rgb24 -start_number 1 walk/walk_%04d.png
  ffmpeg -v error -y -framerate 30 -start_number 1 -i walk/walk_%04d.png -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -vf "scale=out_color_matrix=bt709:out_range=tv" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart walk/walk.mp4
  ffmpeg -v error -y -start_number 1 -i walk/walk_%04d.png -vf "select='not(mod(n\,12))',scale=360:640,tile=5x3" -frames:v 1 -q:v 2 sheets/walk_contact.jpg
fi
if [[ $what == stills || $what == all ]]; then
  for s in living kitchen patio; do ffmpeg -v error -y -i stills/raw/${s}_0001.png -vf format=rgb24 stills/$s.png; done
  ffmpeg -v error -y -f lavfi -i "color=${IV}:size=1080x1350" -i stills/raw/dollhouse_0001.png -filter_complex "[0][1]overlay=format=auto,format=rgb24" -frames:v 1 stills/dollhouse.png
  ffmpeg -v error -y -i stills/living.png -i stills/kitchen.png -i stills/patio.png -i stills/dollhouse.png -filter_complex "[0]scale=540:675[a];[1]scale=540:675[b];[2]scale=540:675[c];[3]scale=540:675[d];[a][b][c][d]hstack=4" -frames:v 1 -q:v 2 sheets/stills_contact.jpg
fi
# round 2 clips: sun sweep and kitchen build (opaque frames straight from Cycles)
for c in sweep kitchen_build; do
  if [[ $what == $c || $what == all ]] && [[ -d $c/frames ]]; then
    ffmpeg -v error -y -framerate 30 -start_number 1 -i $c/frames/${c}_%04d.png -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -vf "scale=out_color_matrix=bt709:out_range=tv" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart $c/$c.mp4
    n=$([[ $c == sweep ]] && echo 8 || echo 6)
    ffmpeg -v error -y -start_number 1 -i $c/frames/${c}_%04d.png -vf "select='not(mod(n\,$n))',scale=360:640,tile=5x3" -frames:v 1 -q:v 2 sheets/${c}_contact.jpg
  fi
done
