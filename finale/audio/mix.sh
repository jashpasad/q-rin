MV=${1:--20}
ffmpeg -y -hide_banner -loglevel error -i vo.mp3 -i music.mp3 -i sfx.mp3 -filter_complex "
[0:a]aresample=48000,highpass=f=80,acompressor=threshold=-20dB:ratio=3:attack=5:release=120:makeup=2,loudnorm=I=-16:TP=-2:LRA=7,adelay=1200|1200,apad=whole_dur=54.6,asplit=3[vo][sc][vs];
[1:a]aresample=48000,atrim=0:54.6,asetpts=N/SR/TB,loudnorm=I=-16:TP=-2,equalizer=f=2200:t=q:w=1.2:g=-6,volume=${MV}dB,afade=t=in:st=0:d=0.8,afade=t=out:st=51.9:d=2.7[mu];
[mu][sc]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=450:makeup=1[mud];
[mud]asplit=2[mud1][ms];
[2:a]aresample=48000,asplit=2[s1][s2];
[s1]volume=-12dB,adelay=7400|7400[sa];
[s2]volume=-5dB,adelay=31850|31850[sb];
[vo][mud1][sa][sb]amix=inputs=4:normalize=0:duration=first,alimiter=limit=0.89[pre];
[pre]loudnorm=I=-14:TP=-1.5:LRA=9[out]" -map "[out]" -ar 48000 -c:a pcm_s16le mix.wav -map "[vs]" -ar 48000 stem_vo.wav -map "[ms]" -ar 48000 stem_mu.wav
for f in stem_vo stem_mu; do echo -n "$f "; ffmpeg -hide_banner -ss 8 -to 46 -i $f.wav -af ebur128 -f null - 2>&1 | grep "I:" | tail -1; done
echo -n "music intro "; ffmpeg -hide_banner -ss 0 -to 1.1 -i stem_mu.wav -af volumedetect -f null - 2>&1 | grep mean_volume
echo -n "music outro "; ffmpeg -hide_banner -ss 48 -to 52 -i stem_mu.wav -af volumedetect -f null - 2>&1 | grep mean_volume
