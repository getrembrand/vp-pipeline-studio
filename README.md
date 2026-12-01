# VP Pipeline Studio

A working simulator of the virtual-production round trip described in the project
documents: a producer marks shots on an edit timeline, each shot leaves DaVinci
Resolve, gets a new AI background, and comes back on the track above the original
for a person to approve.

It follows Whisper's document "Path traced realism for virtual production"
(Akshat Singh, 11 Nov 2026) section by section: how the training data is made,
how a producer uses the tool, what the dashboard shows, and the success criteria.

Everything outside this application is simulated. No footage is read or written,
and the model call returns a plausible answer after a delay. The real Rembrand
model API plugs in at one clearly marked place (see "Connecting the real model").

## What you can do in it

| Screen | Who it is for | What it mimics |
| --- | --- | --- |
| Timeline | Producer | The Resolve edit: V1 originals, V2 results, clip colours, the pre-flight check on each shot's inputs, and the panel with its toggles (keyframe, lighting and time of day, relight the foreground) |
| Jobs | Operator | The dashboard states, the success criteria, the queue, live stage-by-stage progress, delivery checks, log |
| Review | Producer or supervisor | The human gate: play and step through the shot, wipe between original and result, compare and restore versions, approve or send back |
| Training data (hidden by default) | Dataset team | Lumen and Pathtrace pairs, light-ratio tuning, the pattern check, and the human gate before training |
| Pipeline | Anyone new | The ten stages, how proven each one is, the open decisions, and which systems are simulated |

### The training-data screen is hidden

The menu shows four screens: Timeline, Jobs, Review and Pipeline. The training-data screen
is left out on purpose:

- The app follows one shot from the mark in Resolve to the result on V2. Preparing training
  data is a different job, done by a different team at a different time, and it is not one
  of the ten stages.
- Its pictures are single stills and its light values are demo data, so it is the weakest
  part of the demo.

Nothing was deleted. The page, its API (`/api/dataset`) and its tests are all still there.

- To open it once, go to `http://localhost:5173/dataset`.
- To list it in the menu again, copy `frontend/.env.example` to `frontend/.env`, set
  `VITE_SHOW_TRAINING_DATA=true`, and restart the frontend.

The setting is read in `frontend/src/app/featureFlags.ts`.

Clip colours follow the studio convention for the first two states (orange = fix
requested, yellow = queued). The other colours are this app's own choice.

## Run it

Requirements: Python 3.10+ and Node.js 20+.

```bash
make install   # once
make api       # terminal 1: backend on http://127.0.0.1:8000
make web       # terminal 2: front end on http://localhost:5173
```

Then open http://localhost:5173. Interactive API documentation is at
http://127.0.0.1:8000/docs.

Other tasks: `make test`, `make lint`, `make build`, `make help`.

## The pipeline

| # | Stage | System | Status in the documents |
| --- | --- | --- | --- |
| 1 | Read shot from Resolve | Resolve | Fact |
| 2 | Locate layers (plate, matte, Unreal take, camera track) | Pipeline | Planned |
| 3 | Render Lumen and G-buffers | Unreal | Rembrand-reported timing |
| 4 | Create keyframe (path-traced, or image model) | Unreal / model | Rembrand-reported timing |
| 5 | Propagate look across all frames | Rembrand model | Rembrand proposal |
| 6 | Delivery checks | Pipeline | Planned |
| 7 | Relight foreground (optional, AI model) | Rembrand model | Rembrand proposal; Whisper calls it a separate, harder problem |
| 8 | Recomposite foreground over new background | Pipeline | Planned, method open, not yet shown with real talent |
| 9 | Quality score against a manual comp | Pipeline | Planned, metric not chosen |
| 10 | Deliver to V2 | Resolve | Planned |

**Foreground relight is optional.** It runs only when "Relight the foreground with AI" is
ticked in the Send panel, and is otherwise shown as skipped, with the foreground used as
filmed. Its purpose is to make the actors and the new background sit together: an AI model
adjusts the light on the filmed foreground, and the relit plate is what the recomposite
uses. Choosing "Change to" for the time of day ticks it, since new light on the background
usually needs it; it can be unticked. In this app the model is simulated, so the picture
does not change.

**The beauty pass is left out for now.** Whisper's document says the final solution needs
one, to add the dirt and imperfections that clean 3D textures lack, but does not say how it
is made. It is not a stage here until that is defined.

After stage 10 the job waits for a human decision. Approve turns the clip green.
Send back removes the result from V2 and returns the shot to the producer with a note.

The delivery checks are real logic, not simulated: frame count, start timecode,
frame rate, resolution and colourspace of the result must equal the original's.
Use "Test a failure" in the send panel to watch them catch a one-frame-short output.

## How it maps to Whisper's document

| Section of the document | Where it is in the app |
| --- | --- |
| 1. How the training data is made | Training data screen (hidden by default, see above). Each pair keeps the overall luminance and sets the skylight to directional-light ratio. A pair needs a ratio and a material check before the gate, and a person accepts or sends it back. |
| 1. "If a pattern appears" | The pattern table on the same hidden screen. Three accepted pairs within half a stop for one kind of sky count as a pattern, and "Use pattern" then fills in the ratio. |
| 2. How a producer uses it | Timeline, the send panel and the ten stages. |
| 2.1 The dashboard shows | Jobs screen: in progress, stalled, creative decision, technical decision, broken, outlier. |
| 3. Things to solve for | Jobs screen: first-pass acceptance, turnaround per shot, quality score, estimated GPU time and cost per shot. |
| 4. Open points | Shown as "Open decision" on the stages, and listed on the Pipeline screen. |

How the dashboard states are decided:

- **Stalled:** a running job reported no progress for `VPS_STALL_AFTER_SECONDS`.
- **Creative decision:** a result is on V2 and waits for a person.
- **Technical decision:** the delivery checks failed. Someone must retry or drop the shot.
- **Broken:** the job failed for any other reason.
- **Outlier:** a delivered shot scores worse than `VPS_QUALITY_OUTLIER_THRESHOLD`, or took
  more than twice the median time once three shots were delivered.

What is invented for the demo: the quality scores, the light values of the seed pairs,
and the 0.5-stop rule for a pattern. GPU time per shot is estimated from the figures
Rembrand reported, which Whisper has not verified. Cost per shot stays empty until
`VPS_GPU_HOURLY_RATE_USD` is set.

"Test a failure" in the send panel can also make a job stall or score badly, to show
the stalled and outlier states.

## Architecture

The backend uses ports and adapters. Services depend only on interfaces (`ports/`);
the simulated implementations live in `adapters/` and are chosen in one file.

```
backend/src/vp_studio/
  domain/      Entities, enums, the stage list, timecode. No I/O.
  ports/       Interfaces: model client, quality scorer, render gateway, Resolve gateway, repositories, events.
  adapters/    Implementations: simulated model, quality metric, Unreal, Resolve; in-memory stores and event bus.
  services/    Use cases: jobs, pipeline runner, stages, delivery checks, dashboard states, metrics, dataset.
  api/         FastAPI routes, request schemas, error mapping.
  container.py Composition root: the only place that picks concrete adapters.
  seed/        The demo timeline and the demo training pairs.

frontend/src/
  api/         Types, fetch client, React Query hooks, live event subscription.
  app/         Routing and the application shell.
  components/  Shared UI pieces and the shot preview (real frame or drawing).
  features/    One folder per screen: timeline, jobs, review, dataset, pipeline.
  lib/         Pure helpers: timecode, formatting, status labels and colours.
  styles/      Design tokens and global styles.
```

Live updates use Server-Sent Events. The server pushes every job, timeline and
worker change; the front end writes them straight into its cache, so all open
tabs stay in step and screens need no polling.

## Connecting the real model

1. Implement `generate_keyframe`, `propagate` and `relight_foreground` in
   `backend/src/vp_studio/adapters/model/rembrand_http.py`. The contract is
   `RelightModelClient` in `ports/model_client.py`; the module docstring suggests
   an HTTP shape to confirm with the model team.
2. Copy `backend/.env.example` to `backend/.env` and set
   `VPS_MODEL_BACKEND=rembrand` and `VPS_REMBRAND_API_URL`.
3. Restart the backend. The Pipeline screen will show the model as "Connected".

The quality metric plugs in the same way (`ports/quality_scorer.py`), and so does Unreal
(`ports/render_gateway.py`).

## Connecting a real DaVinci Resolve

The adapter is written but **has not been run against a real Resolve**. No machine used so
far has Resolve installed. Its tests drive it with a fake that copies the method names of
Resolve's scripting API (`backend/tests/fake_resolve.py`).

1. Start DaVinci Resolve and open the project and the timeline. Resolve's scripting README
   is written for Resolve Studio; whether the free version accepts outside scripts is not
   confirmed here.
2. In Preferences > System > General, set "External scripting using" to Local.
3. Set `RESOLVE_SCRIPT_API`, `RESOLVE_SCRIPT_LIB` and `PYTHONPATH` as Resolve's scripting
   README describes for your system.
4. Set `VPS_RESOLVE_BACKEND=scripting` in `backend/.env` and restart the backend. The
   Pipeline screen will show Resolve as "Connected".

What it does (`backend/src/vp_studio/adapters/resolve/scripting.py`):

- Reads the shots from video track 1 of the current timeline: name, first frame, length,
  resolution, codec, bit depth, colourspace and source file.
- Reads and writes the state as the clip colour. A clip coloured Orange in Resolve shows up
  here as marked, so the editor can mark shots in Resolve itself. The screen re-reads the
  timeline every 3 seconds.
- Imports a result and places it on video track 2 at the original's first frame, then
  checks that its length matches. Removes it again when a result is sent back.

Three points to check on the first real run, all listed at the top of that file:

- The clip property names ("File Path", "Video Codec", "Bit Depth" and others) are not
  listed in Resolve's README.
- The README does not say whether `endFrame` is inclusive. The adapter tries one reading,
  checks the placed length, and falls back to the other.
- Finding a shot's matte, camera track and Unreal take uses this app's own naming rule
  (`<plate>_matte.mov`, `<plate>_mosys.fbx`, the clip's "Take" value). Whisper's real rule is
  not known. A job stops with the missing file names when they are not found.

Shots read from a real Resolve have no pictures in this app yet: the review screen shows
"No preview" until the results are real files it can serve.

## Opening a shot folder

"Open shot folder" in the top bar reads shots from a folder on disk instead of the demo
timeline. The user gives one path; no files are uploaded or copied. The folder is read by
the backend, so the path is one on the machine that runs it.

The layout is the one asked for in the demo-package request. Nothing in it is required: a
shot with gaps still opens, and the pre-flight check says what is missing.

```
<folder>/
  manifest.json          optional: name, fps, start_timecode, shots (order), unreal_takes
  shots/<shot name>/
    01_plate/            the filmed plate
    02_matte/            the foreground matte
    03_unreal/           the camera track
    04_lumen/            Lumen render or a still of it
    05_keyframe/         names containing "path" or "lora"/"image"
    06_model/            model output, same naming as the keyframes
    08_comp/             names containing "v1"/"original" or "v2"/"result"
    09_meta.json         optional: set, camera, timecode_in, frame_count, resolution,
                         colourspace, codec, bit_depth, unreal_take, marked
```

- Values missing from `09_meta.json` are read from the plate with `ffprobe` when it is
  installed: resolution, frame count, codec and bit depth.
- JPEG, PNG, WebP, MP4 and WebM files in folders 04 to 08 become the pictures and the clips
  the screens show. Other formats, such as ProRes or EXR, are found but cannot be shown in a
  browser, so a real delivery needs web-size copies beside them.
- Shots without a `timecode_in` are placed one after the other from the start timecode.
- The dialog works in two steps. "Check folder" shows a table of what was found and changes
  nothing. "Open on timeline" replaces the timeline and clears all jobs. "Reset demo" goes
  back to the demo timeline.
- Set `VPS_IMPORT_ROOT` to allow folders only from inside one directory.

To try it without real files, build the sample folder and use the "Try the sample folder"
link in the dialog:

```bash
python tools/build_test_clips.py       # needs Pillow and ffmpeg
python tools/build_sample_package.py   # writes samples/demo_package (about 27 MB)
```

The sample is **not a real delivery**: its plates and comps are the held-still test clips,
and its mattes and camera tracks are text placeholders. Two shots have a gap on purpose.

The model, Unreal and the result files are still simulated for shots opened this way. Only
the inputs are real files.

## A delivered shot folder, and the model's output

"Open shot folder" also reads the layout Rembrand delivers, such as
`samples/Bekasi_BPJS_2shots_20261130`: one folder per shot, each with `plate`, `matte`,
`comp`, `lumen`, `pathtrace`, `keyframe` and `unreal` inside.

- **What is read from the files:** frame count, resolution, codec, bit depth, colour tags
  and start timecode of the plate (with `ffprobe`); the Unreal take and the keyframe's frame
  from `<shot>_unreal_render_info.json`; the keyframe from `keyframe/<...>_pathtrace.png`.
- **Web copies.** The videos are ProRes, which a browser cannot play. On opening, the app
  makes a 1280x720 H.264 copy and one still of each view with `ffmpeg`, in `var/proxies`
  (`VPS_PROXY_DIR`). This takes a few seconds the first time; later the copies are reused.
  The shot folder itself is never written to.
- **The model's output is the path-traced video.** The model is being trained to produce
  that video, so the stand-in model hands the file in `pathtrace/` back as its output. The
  model itself is still simulated: no frame is generated here.
- **Watching the run.** While "Propagate look" runs, the viewer shows the output frame by
  frame as each one is reported done, with the frame count, speed, time left and a mark at
  the keyframe. The pace (0.12 s per frame at simulation speed 1.0) is invented.
- **Delivery checks are real for these shots.** The seven values of the output are read
  from the returned file and compared with the plate.
- **Both composites are made by the app.** V1 (the original) is the plate over the Lumen
  render; V2 (the result) is the plate over the model's output. Both go through the matte
  with `ffmpeg`, with a green despill and nothing else: no edge work and no grade. They are
  made when the folder is opened, not during the job.
- **The on-set comp in `comp/` is not used.** A real shot may not come with one, so the
  app does not depend on it.

What to keep in mind:

- The folder has no edit. Shots are placed one after another from 01:00:00:00.
- "V1 original" for these shots is the app's own composite over Lumen, not the edit's V1.
- The delivered matte is white on the background. The Matte view shows it reversed, to
  match the app's "white is the foreground".
- Files without colour tags are shown as "Untagged". Two untagged files pass the
  colourspace check, although their real colour may differ.
- Some delivered files, such as the matte, are tagged HLG. Their web copies keep the pixel values and are
  written as plain Rec.709, with no tone mapping, so they look a little flat. This is on
  purpose: a browser darkens a clip that carries the HLG tag but not a still, so the same
  frame looked different paused and playing.
- The quality score is still invented.

## What each stage takes in and makes

Every stage lists what it is given and what it hands on (the Pipeline screen, and under each
stage on the Jobs screen), and records what it actually worked with: file names, the frame
of the keyframe, the look and the delivery format. For a shot folder this is real: the Lumen,
depth and normals files given to the model are the folder's own.

The model is given the Lumen video, the depth and normals, the path-traced keyframe (and the
frame it shows), the look asked for and the delivery format. It is not given the plate or
the matte; those return at the recomposite. While "Propagate look" runs, the viewer shows
those inputs beside the frames as they arrive.

## Presentation mode

Opening the app with `?present=1` hides, for that browser tab, the notes that say what is
simulated and the "Test a failure" switch: the "Simulation mode" badge, the sidebar note,
the captions under the viewer and the review player, the notes in the folder dialog and
the invented quality score. `?present=0` shows them again. Nothing else changes: the model
is as simulated as before, only the screen says less.

Figures that are invented (turnaround per shot, the quality score) are left out of the
Jobs screen in this mode, and the quality stage shows its description instead of its value.

`docs/walkthrough/vp-pipeline-studio-tour.mp4` is a 2 min 41 s screen recording of the app
on the two Bekasi shots (1920x1080, no sound), with a caption for each of nine steps. It was
recorded in this mode with Microsoft Edge driven headlessly, so it also does not say that the
run is simulated. The two panels on the Pipeline screen that describe the simulation are
hidden in this mode.

`docs/walkthrough/bekasi-demo.pptx` and `bekasi-demo.html` are a 15-slide deck on the two
Bekasi shots, and `bekasi-stages.pptx` and `bekasi-stages.html` are an 18-slide deck that
takes the ten stages one at a time. Both use screenshots taken in this mode and do not say
that the run is simulated. The pictures marked "path-traced look" are the path-traced
renders from the shot folder, not frames made by a model. In `bekasi-stages` every stage
slide shows what goes in, what comes out, the stage as the app shows it, pictures from the
two shots and a question for the team; the last slide lists all the questions.

## Pre-flight: are a shot's inputs in place?

Before a shot can be sent, seven things are checked: plate, matte, Unreal take, camera track,
path-traced keyframe, frame range and format. The Inspector on the Timeline screen lists them
for the selected shot.

- A shot with something missing cannot be sent. It is unticked in the Send panel with the
  reason beside it, and the other shots still go. The backend refuses it as well.
- "Fix" on the take, matte or camera track lets the user give the right value in place. The
  take field offers the takes already named in the folder.
- For files, the check is that a file exists at the path. For the Unreal take, the check is
  only that a name is given: nothing here can look inside the Unreal project.
- On the demo timeline the files were never on this machine, so the checks show a dash
  ("demo data, not checked") and never block.
- The same checks run on shots read from a real Resolve.

Not built: remembering a naming rule after one fix and applying it to the other shots.

## The path-traced keyframe comes from the user

The model spreads the look of one path-traced frame over the whole shot. This app is not
connected to Unreal, so it cannot render that frame. The user gives it, one still per shot.

- **Import** on the "PT keyframe" line of the Inspector takes a PNG, JPEG, WebP, EXR or TIFF
  file, up to 256 MB. "Change" replaces it and "Remove" takes it away.
- **Which frame it shows** is typed in the Frame field, counted from 1. When the field is
  empty, the frame is read from a timecode in the file name, such as
  `B_B001_0004_keyframe_09-21-12-15_pathtrace.png`. Without one, frame 1 is used.
- A picture whose shape differs from the shot's is refused (needs `ffprobe`).
- In a shot folder, a file in `05_keyframe` with "path" in its name is taken as the keyframe.
- A shot from a folder or from Resolve cannot be sent with "Path-traced keyframe" until it has
  one. Choosing "Image model keyframe" in the Send panel needs no import.
- On the demo timeline the keyframe is not required: without an import, the Unreal render is
  simulated as before. An imported keyframe is used there too.
- The Keyframe view shows the imported picture when a browser can display it (not EXR or TIFF).

Imported files are kept in `var/uploads/keyframes` (`VPS_UPLOAD_DIR`) and are deleted by
"Reset demo". What is not checked: that the picture really is path traced, that it matches
the Lumen render of that frame, and that its light matches. The model is simulated, so the
keyframe is recorded in the job but does not change any picture yet.

## Versions of a shot

Every job for a shot is one version (v01, v02, ...). The Review screen lists them all and
marks the one on V2.

- **Compare with** switches the left side of the wipe from the original to another version.
  The model is simulated, so every version shows the same picture for now.
- **Restore** puts an older version back on V2 in place of the current one. The restored
  version waits for a fresh review, whatever was decided about it before.
- A version taken off V2 before anyone reviewed it is shown as "Replaced on V2" and can no
  longer be approved, so nobody approves something that is not on the timeline.

## Delivery checks

A result is only placed on V2 if seven values match the original shot: frame count, start
timecode, frame rate, resolution, colourspace, codec and bit depth. The last three are what
make a result grade the same way as the plate in Resolve. To see them fail, choose
"Model returns 8-bit H.264 in sRGB" under "Test a failure" on the Timeline screen.

In this build the values are what the simulated model says it returned. With real files
they must be read from the file itself (for example with `ffprobe`), which is not built.

## Configuration

All settings are environment variables prefixed with `VPS_`; see `backend/.env.example`.
The most useful ones while testing are `VPS_SIMULATION_SPEED` (2.0 is twice as
fast) and `VPS_WORKER_COUNT`.

## Real frames in the demo

The timeline holds five Rumah Bekasi shots (BPJS, episode 2) whose pictures come from the
documents in `../doc`:

| Shot | Real frames available | Source |
| --- | --- | --- |
| `B_B001_0004` (#38, night) | Original comp, result comp, Lumen, both keyframes, model output, stage recording | 12-clip comparison, Response_Feedback deck, Round 105 |
| `B_B001_0014`, `B_B001_0017` | Original comp and result comp, with the actors | Response_Feedback deck |
| `B_B002_0004` (#42), `A_A002_0024` (#45) | Lumen, both keyframes, model output, stage recording. No actors in frame | 12-clip comparison, Round 105 |

The training-data screen (hidden by default) shows seven Lumen and Pathtrace still pairs from the 24 Nov status
deck (their take names match the Unreal project in `samples/bekasi`) and three before/after
tuning sets from Round 105. To rebuild the pictures:

```bash
python tools/build_bekasi_media.py ../doc
```

The script needs Pillow, python-pptx and the `pdfimages` command.

### Test clips for the player

The three shots with an original and a result comp also have a playable clip of each, so
the review player can be tried: play, pause, loop, quarter and half speed, a scrub bar, and
single-frame steps (Space, Left, Right, Home, End). Both sides of the wipe stay on the same
frame.

These clips are **not footage**. Each is one still held for the shot's 125 frames, with the
frame number and timecode burned into a bar at the bottom. The counter is the only thing that
moves; it shows that the player lands on the right frame. To rebuild them:

```bash
python tools/build_test_clips.py
```

The script needs Pillow and `ffmpeg` with libx264.

## Known limits

- State is kept in memory and is lost when the backend restarts. This includes an opened shot
  folder and any fixes made on the pre-flight list.
- The pictures are real frames of the Rumah Bekasi shots, cut out of the project decks by
  `tools/build_bekasi_media.py`. Nothing is rendered or generated by this app. The clips in the
  review player are those stills held for the length of the shot, not moving footage. Views the decks do not contain (depth, normals, matte) are greyed out.
- The "AI background" frame is a small tile cut from Rembrand's comparison strip, so it is soft.
- Quality scores for three shots are the LPIPS figures reported in Rembrand's 12-clip deck.
  Other shots still get an invented score, and the dashboard average mixes the two.
- Unreal take paths and the light values on the training-data screen are demo data.
- The walkthrough decks in `docs/walkthrough` follow the four-screen menu and the Rumah Bekasi
  shots. They have no slides on the hidden training-data screen; the coverage slide lists it as
  "Hidden". They have ten steps on the demo timeline, then four slides on opening a shot folder,
  the pre-flight check and importing the path-traced keyframe, then three slides on a run with
  the delivered Bekasi shots.
- There is no authentication. Do not expose the backend beyond your machine.
- Timing estimates shown per stage are quoted from the project documents, not measured here.
