# Finale demo video

`Jalebi_demo.mp4`: 54.5 s, 1080p60, narrated. It shows a controlled bank twin; session types are measured, business weights and the bank model are synthetic. Voiceover, music and sound effect were generated with ElevenLabs (voice: Abhinav); captions are timed from the voiceover's word timestamps (`audio/words.json`).

Rebuild: `python render.py 60` (Playwright + Chrome + ffmpeg) renders `video_only.mp4` from `demo.html` and the real scale-9 captures in `video_data.json`; `audio/mix.sh` mixes `vo.mp3`, `music.mp3`, `sfx.mp3` (not committed) into `mix.wav`, then mux with ffmpeg.
