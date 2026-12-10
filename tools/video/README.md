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

## Proof-of-concept film

`record_poc.mjs` with `overlay_poc.js` records `docs/walkthrough/vp-pipeline-studio-poc.mp4`
on the folder built by `tools/poc/build_poc.py` (set `POC_FOLDER` to its path). Eight
chapters: open the folder, a stage take layer by layer, the input checks, the stage take up
to the model step, the two finished shots, every stage, review, and the timeline.
`ONLY=3 node record_poc.mjs` stops after chapter 3, for a quick check.

```bash
node record_poc.mjs
ffmpeg -f concat -safe 0 -i frames.txt -vf "fps=30,fade=t=in:st=0:d=0.8,format=yuv420p" -c:v libx264 -crf 19 poc.mp4
```

## POC film with the real models

The film of the proof of concept on the POC machine, with the real keyframe and
propagation models. Three parts, joined by `build_film.sh`:

| Part | Made by | What it is |
| --- | --- | --- |
| Intro | `render_scenes.mjs intro` | Title, and the pipeline in five steps |
| App | `record_film.mjs` | One shot taken through the app live: layers, choosing the keyframe frame, AI keyframe, propagation, delivery checks, result, review. The two waits for the models are time-lapse, with a badge. |
| Outro | `render_scenes.mjs outro` | Each shot's original and new composite with a moving cut, the measured times, the close |

Every time in the film is read from the jobs (`film_assets.py` writes them to
`film_data.json`; `record_film.mjs` reads them from the job it ran). None is typed in.

```bash
# 1. on the POC machine, after all shots have been run and their jobs listed in runs.json
backend/.venv/bin/python tools/video/film_assets.py runs.json var/film
# 2. on the laptop: fetch var/film into <work>, then
node render_scenes.mjs intro <work>
node record_film.mjs <work>            # APP=http://127.0.0.1:5273 by default (the tunnel)
node render_scenes.mjs outro <work>
./build_film.sh <work> ../../docs/walkthrough/rembrand-vp-poc-film.mp4
```

`film_scenes.html` draws exactly the frame it is asked for, so the result clips are in the
film frame for frame whatever the browser's speed. Needs Node 22, Edge, ffmpeg.
