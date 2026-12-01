# Tour video

`record.mjs` records `docs/walkthrough/vp-pipeline-studio-tour.mp4`: it drives Microsoft Edge
headlessly through the app on the two-shot Bekasi folder, saves frames, and writes
`frames.txt` for ffmpeg. `overlay.js` adds the caption bar, pointer and title cards;
`cdp.mjs` is a small DevTools client. Needs Node 22, Edge at `/usr/bin/microsoft-edge`,
ffmpeg, and the app running on ports 5173 and 8000 with the Bekasi folder in `samples/`.

```bash
node record.mjs
ffmpeg -f concat -safe 0 -i frames.txt -vf "fps=30,format=yuv420p" -c:v libx264 -crf 19 tour.mp4
```

The folder path inside `record.mjs` is the one on the machine it was written on.
