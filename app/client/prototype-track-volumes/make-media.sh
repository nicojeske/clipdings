#!/usr/bin/env bash
# PROTOTYPE, throwaway (#98). Builds media/ from private local material, which is never committed:
#   $1: folder with the voices split off by demucs (<clip>/vocals.wav), $2: a Nightcap Recording folder with game sound.
# Mic and Voice are the split voices, cut by who speaks; Other is made-up music. Real Tracks with speech don't exist yet.
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p media; cd media
STEMS=$1 REC=$2 T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
enc=(-c:v libx264 -preset veryfast -pix_fmt yuv420p -g 120)

python3 - "$T/music.wav" <<'P'
import sys, wave, math, array
r=48000; n=r*21; notes=[220,277.2,329.6,440,329.6,277.2]; ch=[1,0.84,1.12,0.94]
a=array.array('h')
for i in range(n):
    t=i/r; b=int(t/0.25); f=notes[b%6]*ch[int(t/3)%4]; e=math.exp(-6*(t%0.25))
    a.append(int(5200*(e*math.sin(2*math.pi*f*t)+0.6*math.sin(2*math.pi*f/4*t))))
w=wave.open(sys.argv[1],'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(r); w.writeframes(a.tobytes())
P

# finish <id> <title> <seconds> <video input args...>: needs $T/<id>-{game,mic,voice,other}.wav
finish() {
  local id=$1 title=$2 d=$3; shift 3; mkdir -p "$id"
  local s="$T/$id"
  ffmpeg -v error -y "$@" -i "$s-game.wav" -i "$s-mic.wav" -i "$s-voice.wav" -i "$s-other.wav" -filter_complex \
    "[1:a]asplit[g][g2];[2:a]asplit[m][m2];[3:a]asplit[v][v2];[4:a]asplit[o][o2];[g2][m2][v2][o2]amix=4:normalize=0:duration=first[mix];[0:v]scale=1920:-2,split[a][b];[b]scale=-2:480[b2]" \
    -map '[a]' -map '[mix]' -map '[g]' -map '[m]' -map '[v]' -map '[o]' -t "$d" "${enc[@]}" -b:v 6M -c:a aac -b:a 128k -ar 48000 -ac 2 \
    -disposition:a:0 default -movflags +faststart "$id/video.mp4" \
    -map '[b2]' -map 0:a? -t "$d" "${enc[@]}" -b:v 1M -an "$id/v480.mp4" 2>&1 | grep -v 'Stream map' || true
  ffmpeg -v error -y -i "$id/v480.mp4" -i "$id/video.mp4" -map 0:v -map 1:a:0 -c copy -movflags +faststart "$id/video-480p.mp4"; rm "$id/v480.mp4"
  local n=1; for t in game mic voice other; do ffmpeg -v error -y -i "$id/video.mp4" -map "0:a:$n" -c copy -movflags +faststart "$id/$t.m4a"; n=$((n+1)); done
  ffmpeg -v error -y -ss 1 -i "$id/video.mp4" -frames:v 1 "$id/poster.jpg"
  echo "{\"title\":\"$title\",\"duration\":$d,\"width\":1920,\"height\":540,\"has480\":true,\"tracks\":[{\"name\":\"game\"},{\"name\":\"mic\"},{\"name\":\"voice\"},{\"name\":\"other\"}]}" > "$id/clip.json"
}
to() { ffmpeg -v error -y "$@"; }
P='-ar 48000 -ac 2'

erleuchtung() {
  local V=$STEMS/erleuchtung/vocals.wav s=$T/erleuchtung
  to -i "$HOME/Videos/Erleuchtung.mp4" -i "$V" -filter_complex "[0:a]aresample=44100[x];[1:a]volume=-1[y];[x][y]amix=2:normalize=0,volume=-4dB" $P "$s-game.wav"
  to -i "$V" -af "volume='if(between(t,2.2,6.8),1,0)':eval=frame" $P "$s-mic.wav"
  to -i "$V" -af "volume='if(between(t,2.2,6.8),0,1)':eval=frame" $P "$s-voice.wav"
  to -i "$T/music.wav" $P "$s-other.wav"
  finish erleuchtung Erleuchtung 20.9 -t 20.9 -i "$HOME/Videos/Erleuchtung.mp4"
  for k in silent notracks broken; do rm -rf $k; cp -r erleuchtung $k; done
  sed -i 's/{"name":"mic"}/{"name":"mic","silent":true}/;s/{"name":"other"}/{"name":"other","silent":true}/;s/"title":"[^"]*"/"title":"Mic and Other silent"/' silent/clip.json
  to -i silent/video.mp4 -filter_complex "[0:a:1][0:a:3]amix=2:normalize=0[m]" -map 0:v -map '[m]' -c:v copy -c:a aac silent/v.mp4 && mv silent/v.mp4 silent/video.mp4
  sed -i 's/"tracks":.*/"tracks":[]}/;s/"title":"[^"]*"/"title":"Clip without Tracks"/' notracks/clip.json
  sed -i 's/"title"/"broken":true,"title"/;s/"title":"[^"]*"/"title":"Tracks fail to load"/' broken/clip.json
  mkdir -p long; to -stream_loop 15 -i erleuchtung/video-480p.mp4 -t 300 -c copy -movflags +faststart long/video.mp4; cp long/video.mp4 long/video-480p.mp4; cp erleuchtung/poster.jpg long/
  for t in game mic voice other; do to -stream_loop 15 -i erleuchtung/$t.m4a -t 300 -c copy -movflags +faststart long/$t.m4a; done
  sed 's/"duration":[0-9.]*/"duration":300/;s/"title":"[^"]*"/"title":"5 minutes"/' erleuchtung/clip.json > long/clip.json
}
bodycam() {
  local V=$STEMS/bodycam/vocals.wav s=$T/bodycam m='between(mod(t,15.66),3.8,4.65)+between(mod(t,15.66),5.05,5.95)+between(mod(t,15.66),6.55,9.25)+between(mod(t,15.66),9.9,10.15)+between(mod(t,15.66),11.1,14.6)'
  cat "$REC"/init-stream0.m4s $(ls "$REC"/chunk-stream0-* | head -30) > "$T/v.mp4"; cat "$REC"/init-stream2.m4s $(ls "$REC"/chunk-stream2-* | head -30) > "$T/a.mp4"
  to -ss 25 -i "$T/a.mp4" $P "$s-game.wav"
  to -stream_loop 3 -i "$V" -af "volume='if($m,0.6,0)':eval=frame" $P "$s-mic.wav"
  to -stream_loop 3 -i "$V" -af "volume='if($m,0,0.6)':eval=frame" $P "$s-voice.wav"
  to -stream_loop 3 -i "$T/music.wav" $P "$s-other.wav"
  finish bodycam "Immer diese Leute" 60 -ss 25 -t 60 -i "$T/v.mp4"
}
sync() {
  local s=$T/sync c='lt(mod(t+%s,4),0.03)*sin(2*PI*%s*t)*0.7'
  to -f lavfi -i "aevalsrc='$(printf "$c" 0 1000)':s=48000:d=60" $P "$s-game.wav"; to -f lavfi -i "aevalsrc='$(printf "$c" 2 1600)':s=48000:d=60" $P "$s-mic.wav"
  to -f lavfi -i "aevalsrc='0.05*sin(2*PI*220*t)':s=48000:d=60" $P "$s-voice.wav"; to -f lavfi -i "aevalsrc='0.05*sin(2*PI*330*t)':s=48000:d=60" $P "$s-other.wav"
  # A bar runs across; when it hits the line in the middle the picture flashes and a click sounds, every 2 s.
  to -f lavfi -i "color=0x102030:s=1920x540:r=60:d=60" -f lavfi -i "color=white:s=12x300:r=60:d=60" -filter_complex \
    "[0]drawbox=x=957:y=60:w=6:h=420:color=red:t=fill,drawbox=color=white:t=fill:enable='lt(mod(t,2),0.05)'[b];[b][1]overlay=x='954+mod(t+1,2)*900-900':y=120:eval=frame" "${enc[@]}" -b:v 4M "$T/sync.mp4"
  finish sync "Sync test" 60 -i "$T/sync.mp4"
}
for f in ${3:-erleuchtung bodycam sync}; do "$f" & done; wait
du -sh ./*
