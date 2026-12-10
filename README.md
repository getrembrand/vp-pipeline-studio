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

## The POC machine

The POC runs on one cloud machine with a 80 GB GPU (`moawad-dev-2`, zone `us-central1-c`).
The app, the keyframe model and the POC shots are all on it. A laptop only views it.

Where things are on the machine:

| What | Where |
| --- | --- |
| The code (this repository) | `~/workspace/vp-pipeline-studio` |
| The POC shots | `~/workspace/vp-pipeline-studio/samples/POC_Bekasi` |
| The LoRAs and which set uses which | `~/workspace/vp-pipeline-studio/models/tracelift/loras`, `loras.json` |
| The model's Python environment | `~/workspace/vp-pipeline-studio/models/tracelift/env` |
| The base model (31 GB) | `~/models/Qwen/Qwen-Image-2.1` |
| Generated keyframes | `~/workspace/vp-pipeline-studio/var/keyframes` |
| Logs | `~/workspace/vp-pipeline-studio/var/*.log` |

The steps, from the laptop, in this order:

1. Start the machine in the cloud console.
2. `tools/poc/machine.sh ssh-config` writes the entry `A100-machine-moawad` in `~/.ssh/config`. Do it
   again each time the machine was stopped and started, because its address changes.
3. `tools/poc/machine.sh start` starts the four services (keyframe model, propagation
   model, API, web server), `status` shows them.
4. `tools/poc/machine.sh open` and then http://localhost:5273 in a browser. In the app, open
   the folder `/home/<you>/workspace/vp-pipeline-studio/samples/POC_Bekasi`.
5. After changing code on the laptop: `tools/poc/machine.sh push`, then `restart`.
6. Stop the machine in the cloud console when done. It bills while it runs.

Opening it from any machine, without SSH: `tools/poc/machine.sh publish` asks for a name
and a password and puts the app on the internet at `https://<the machine's IP, with
dashes>.sslip.io`, behind that one shared name and password. `status` prints the address.
`tools/poc/machine.sh unpublish` takes it off again. The address changes when the machine
is stopped and started, unless a fixed IP is reserved for it in the cloud console. The app
has no accounts of its own: whoever has the password can start GPU jobs and open any
folder on the machine, so give it only to people who should have that.

Why it is quick to load: the web server (Caddy) serves the built front end, compressed,
instead of the development server; web copies of the videos are about a quarter of their
earlier size; keyframes are shown as small JPEGs. A direct HTTPS connection is also about
ten times faster than the SSH tunnel was measured to be from Egypt.

In VS Code (with the Remote - SSH extension): F1, "Remote-SSH: Connect to Host", `A100-machine-moawad`,
then File > Open Folder > `/home/<you>/workspace/vp-pipeline-studio`. While that window is
open the app is also at http://localhost:5273, so step 4's `open` is not needed.
On the machine itself the same services are run with `tools/poc/services.sh start|stop|restart|status`.

## The POC on GKE (in place of the A100 VM)

The same four services, in one pod with one A100 80GB, on cluster `rembrand-ai-cluster1a`
(flex-start pool `gpu-nodes-a100-80gb-flex`, used because standalone A100 VMs kept hitting
stockouts). Everything is in `tools/gke/`:

| File | What it is |
| --- | --- |
| `vp-studio.yaml` | The disk `vp-studio-data-c` (300 GB SSD, us-central1-c) as a volume, and the pod |
| `start_all.sh` | What the pod runs: `tools/poc/services.sh start`, then it stays up while all four listen |
| `update_code.sh` | Sends this laptop's code to the pod (ConfigMap `vp-studio-code`) and restarts it |
| `open.sh` | A private tunnel to the pod; the app is then at http://localhost:5273 |
| `vp-studio-split.yaml` | Not in use: web on a CPU pod and each model on its own GPU, which needs ~120 GB of shared storage |

The disk is mounted at `/home/ahmed`, laid out as on the old VM: the code in
`workspace/vp-pipeline-studio`, the base models in `models`, Python and Node in `.local`.
The pod lays the code from the ConfigMap over it each time it starts.

    kubectl scale deploy/vp-studio --replicas=0   # stop: the GPU stops billing (the disk stays)
    kubectl scale deploy/vp-studio --replicas=1   # start: a node is found, then the pod starts
    kubectl logs deploy/vp-studio                 # what the pod printed; the services' logs are in var/*.log

A flex-start node runs for at most 7 days; the pod then starts again on a new node with the
same disk. The app keeps jobs in memory, so its job list starts empty after every restart.

## The pipeline

| # | Stage | System | Status in the documents |
| --- | --- | --- | --- |
| 1 | Read shot from Resolve | Resolve | Fact |
| 2 | Locate layers (plate, matte, Unreal take, camera track) | Pipeline | Planned |
| 3 | Render Lumen and G-buffers | Unreal | Rembrand-reported timing |
| 4 | Create keyframe (TraceLift, or your own path-traced still) | Rembrand model / Unreal | Rembrand proposal |
| 5 | Propagate look across all frames | Rembrand model | Rembrand proposal |
| 6 | Delivery checks | Pipeline | Planned |
| 7 | Relight foreground (optional, AI model) | Rembrand model | Rembrand proposal; Whisper calls it a separate, harder problem |
| 8 | Recomposite foreground over new background | Pipeline | Planned, method open, not yet shown with real talent |
| 9 | Quality score against a manual comp | Pipeline | Planned, metric not chosen |
| 10 | Deliver to V2 | Resolve | Planned |

**Foreground relight is optional.** It runs only when "Relight the foreground" is pressed
after the result is on V2, and is otherwise shown as skipped, with the foreground used as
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

## Connecting the real models

There are two models. Until they are connected, a placeholder answers for each one.

| Step | Model | Goes in | Comes out | Placeholder hands back |
| --- | --- | --- | --- | --- |
| **Keyframe generation** (TraceLift) | Qwen Image Edit | One frame of the original background | One image: that frame with a path-traced look | The path-traced still in the shot's `keyframe/` folder |
| **Keyframe propagation** | LTX Ripple | The keyframe, and the original background video | The background video with the keyframe's look | The path-traced video in the shot's `pathtrace/` folder |

"The original background" is the background the user provides for the shot: the Lumen
render in the shot's `lumen/` folder. For the keyframe, the still of that frame in the
`keyframe/` folder (`*_lumen.png`) is given when the folder has one; otherwise the video and
the frame number are given.

**The placeholders call no model.** They wait (about 5 seconds for a keyframe, a few
seconds for a shot), report progress, and return the file above. A shot whose folder has no
such file stops at that step with a message, instead of inventing a result.

### Keyframe generation with the real model (per-scene LoRAs)

The model team's inference code and LoRAs are connected. It is off by default.

| What | Where |
| --- | --- |
| The model team's script, unchanged, and its environment setup | `tools/tracelift/run_lora.py`, `tools/tracelift/setup.sh` |
| The same inference for one frame, which the app starts | `tools/tracelift/run_keyframe.py` |
| The LoRAs (168 MB each, not in git) | `models/tracelift/loras/` |
| Which LoRA a shot uses, by its set | `models/tracelift/loras.json` |
| The backend that runs it | `backend/src/vp_studio/adapters/model/qwen_lora.py` |

A shot's set decides its LoRA (`loras.json`). For the POC folder both Bekasi (BPJS) sets
use the same file, so no keyframe waits for the model to be loaded again with another LoRA:

| Set | Shots | LoRA |
| --- | --- | --- |
| `DS_BPJS_L01_Day_Lumen` | A_A002_0024, A_CAM1_t4, A_CAM1_t5, B_CAM1_t2 | `Bekasi_20261123_step3000` |
| `BPJS_EPS1_Lumen` | B_B001_0004 | `Bekasi_20261123_step3000` |

`Bekasi_20261120_step3000` is still in `models/tracelift/loras/`, not used. Until
10 December 2026 the day set used it.

To switch it on, on a machine with one NVIDIA GPU of at least 48 GB, Python 3.12 and a
driver for CUDA 13.0:

```bash
cd models/tracelift && bash ../../tools/tracelift/setup.sh
```

```bash
VPS_KEYFRAME_BACKEND=qwen_lora uvicorn vp_studio.main:app
```

- The first keyframe downloads the base model Qwen/Qwen-Image-2.1 (33 GB) into `~/models`
  (`VPS_TRACELIFT_BASE_MODEL_DIR`). Check its licence before using outputs outside research.
- A keyframe takes about 50 s on an A100 (the model team's figure), plus loading the model
  each time: the script is started once per keyframe.
- The keyframe is 1920x1056: the model crops 12 px off the top and bottom of a 1080p frame.
- Keyframes are written to `var/keyframes` (`VPS_KEYFRAME_DIR`).
- A shot whose set is not in `loras.json` stops at the keyframe step with a message.
- On a smaller GPU the script stops and says how much memory the GPU has.

### Keyframe model on another machine (the GPU machine)

When the app is not on the GPU machine, a small service runs there and the app talks to it.
The app sends the background frame, follows the job, and fetches the keyframe. The model
stays loaded between keyframes; it is loaded again only when a shot needs another scene's
LoRA.

On the GPU machine (copy `tools/tracelift/` and `models/tracelift/` there first):

```bash
cd models/tracelift && bash ../../tools/tracelift/setup.sh && source env/bin/activate
```

```bash
python ../../tools/tracelift/serve.py --loras . --port 8765
```

On this machine, open a tunnel to it, then start the app against it:

```bash
gcloud compute ssh <machine> --zone <zone> -- -N -L 8765:127.0.0.1:8765
```

```bash
VPS_KEYFRAME_BACKEND=tracelift VPS_TRACELIFT_API_URL=http://127.0.0.1:8765 VPS_TRACELIFT_TRANSFER_FILES=true uvicorn vp_studio.main:app
```

- The service listens on the GPU machine's own address only, so it is reached through the
  tunnel. Set `TRACELIFT_API_KEY` there and `VPS_TRACELIFT_API_KEY` here to also ask for a key.
- The calls it answers are listed at the top of `tools/tracelift/serve.py`. They follow the
  job shape in `http_jobs.py` (a Rembrand proposal) plus two calls that carry files.

### Replacing a placeholder with the model

Each placeholder has one method to replace. Nothing else in the application changes.

| Step | File | Replace the body of | It is given | It must return |
| --- | --- | --- | --- | --- |
| Keyframe generation | `backend/src/vp_studio/adapters/model/simulated_keyframe.py` | `_run_model` | `request.background_image` (or `request.background_video` and `request.frame_index`), `request.output_path` | The path of the image it wrote |
| Keyframe propagation | `backend/src/vp_studio/adapters/model/simulated.py` | `_run_model` | `request.keyframe.path`, `request.background_video`, `request.output_path` | The path of the video it wrote |

- Call `on_progress(fraction, message)` while the model works, so the app shows progress.
- Raise `ModelError("reason")` on failure. The shot stops at that step and shows the reason.
- The returned video is measured from disk (frame count, resolution, codec, bit depth,
  timecode) and the delivery checks judge those measurements.
- The requests are defined in `backend/src/vp_studio/ports/model_client.py`. The fields that
  go to the model are listed there in `KEYFRAME_MODEL_FIELDS` and `PROPAGATION_MODEL_FIELDS`.

### Or: the models behind an HTTP API

If the models run as a service, adapters for that are already written, each switched on by
its own setting, so one can go live before the other.

| Model | Adapter | Switch |
| --- | --- | --- |
| Keyframe generation | `adapters/model/tracelift_http.py` | `VPS_KEYFRAME_BACKEND=tracelift`, `VPS_TRACELIFT_API_URL`, `VPS_TRACELIFT_API_KEY` |
| Keyframe propagation, foreground relight | `adapters/model/rembrand_http.py` | `VPS_MODEL_BACKEND=rembrand`, `VPS_REMBRAND_API_URL`, `VPS_REMBRAND_API_KEY` |

Copy `backend/.env.example` to `backend/.env`, set the switch and address, and restart the
backend. The Pipeline screen then shows that model as "Connected".

**These adapters are tested against a fake server, not against the models.** They speak the
shape below, which is Rembrand's proposal and is not agreed with the model team. It lives in
one file, `adapters/model/http_jobs.py`.

```
POST   {url}/v1/tracelift/keyframes        the model inputs as JSON  ->  {"id": "..."}
GET    {url}/v1/tracelift/keyframes/{id}   ->  {"state": "queued" | "running" | "succeeded" | "failed",
                                                "progress": 0..1, "message": "...",
                                                "output": {"path": "...", "frame_index": 62},
                                                "error": "..."}
DELETE {url}/v1/tracelift/keyframes/{id}   sent when the job is cancelled in the app

POST / GET / DELETE {url}/v1/propagations[/{id}]           output: path
POST / GET / DELETE {url}/v1/foreground-relights[/{id}]    output: path
```

- **What is sent** is only the model inputs in the first table, plus the job id, the shot
  name and where to write the output.
- **Files are named by path.** The model must see the same storage as this application. If it
  cannot, uploading the files first is extra work that is not built.
- **The key** is sent as `Authorization: Bearer <key>`.
- **Progress** is asked for every `VPS_MODEL_POLL_SECONDS` (default 2) and a job is given up
  after `VPS_MODEL_TIMEOUT_SECONDS` (default 3600). A failure, a refusal or a timeout stops
  the shot at that step with the reason shown.
- **The returned video is measured from disk** for the delivery checks. If this machine
  cannot read it, the checks use what the model reports about it, and what was asked for
  where the model says nothing.

The quality metric plugs in the same way (`ports/quality_scorer.py`), and so does Unreal
(`ports/render_gateway.py`).

## Keyframe propagation with LTX Ripple

The propagation model is LTX-2.5 (Lightricks) with the LTX Ripple IC-LoRA (WepeNerd):
https://huggingface.co/WepeNerd/LTX-Ripple. It carries the look of the first frame over
the video. `tools/ripple/run_propagation.py` runs it for one shot, the way the LoRA's own
demo does (8 distilled steps, no CFG, LoRA strength 1.35), and adds what a shot needs:

- All frames at the shot's own frame rate, and an output that lines up frame for frame
  with the input. A 125-frame shot runs as 129 model frames (125 plus the keyframe, the
  next valid length).
- Any keyframe frame (two passes when it is not frame 0).
- The whole picture, resized: 1920x1080 goes in as 1280x704 and the result is resized back
  to the delivery size. Nothing is cropped, nothing is padded, and nothing is copied from
  the original frame into the result. The keyframe model is fed the same way (the whole
  frame resized to its 1920x1056, the keyframe saved at 1920x1080).
- Speed: the model stays on the GPU. The prompt is fixed, so it is encoded once and the
  text encoder is then taken off the GPU. Measured on an A100 80 GB: about 87 s for a
  125-frame shot, 80 s for 121 model frames, the same from shot to shot. `--offload` is the
  slow, small-memory way (160 to 220 s).
- `--upsample` (off) tries LTX's latent upsampler; alone it smeared fine texture.

On the POC machine its environment is `models/ripple/env` and the LoRA is in
`models/ripple/lora`. The base model `Lightricks/LTX-2.5-Diffusers` (about 70 GB of it is
used) is gated: accept its terms on Hugging Face and run `hf auth login` on the machine;
it is then fetched to `~/models` on first use.

    models/ripple/env/bin/python tools/ripple/run_propagation.py \
        --video <shot>/lumen/<shot>_lumen.mov --keyframe <keyframe.png> \
        --lora models/ripple/lora/LTX25_Ripple_v11.safetensors --out var/ripple/<shot>_bg.mov

How the app uses it on the POC machine:

- `tools/ripple/serve.py` is the propagation service (port 8766). The app's "Propagate"
  step sends it the keyframe, the Lumen video, the size to deliver and whether the plate
  is colour-tagged, and gets back the path of the new video (`VPS_MODEL_BACKEND=rembrand`,
  `VPS_REMBRAND_API_URL=http://127.0.0.1:8766`; `tools/poc/services.sh` sets both).
- The new video is ProRes 422 HQ, 10-bit, at the plate's size, with as many frames as the
  shot, so the delivery checks judge the real file.
- When the file is back, web copies of it and of the plate over it are made, and the
  viewer's "AI background" and result show this job's own output.
- The step shows its measured processing time.
- The keyframe model and this one do not fit in the GPU together. They take turns
  (`tools/gpu_turn.py`). See "Keeping both models fast" below for what a switch costs.

### Keeping both models fast

A shot needs both models, one after the other, and the GPU holds one at a time. Three things
keep the waiting short; all are automatic:

- **Loaded at start.** Both model services start with `--preload`: each loads its model
  when it starts, not when the first job arrives. The keyframe service loads the scene
  (LoRA) used last, else the first one in `loras.json`. A job sent while they load waits
  for them (about two to four minutes after a start).
- **A copy of the weights stays in memory.** After loading, each service keeps a
  page-locked copy of its weights in the computer's memory. Giving up the GPU is then only
  dropping the GPU's copy, and coming back is one fast copy. Measured before this change:
  about 38 to 40 s per switch (25 s out, 10 to 14 s in).
- **The GPU is handed over ahead of the job.** After a keyframe the propagation model is
  asked to come onto the GPU (`POST /warm`), and after a propagation the keyframe model.

`tools/poc/services.sh status` says where each model is: on the GPU, waiting in memory, or
not loaded yet. `tools/poc/machine.sh models` restarts only the two model services (the app
and its jobs are kept). `tools/poc/machine.sh autostart on` makes the machine start all four
services, models loading, at every boot.

Not made faster: a keyframe for a shot of a set with another LoRA loads the model again
(about 40 to 60 s). The POC's five shots all use one LoRA, so this does not happen there.
- "Relight foreground" has no real model behind it on the POC machine; leave it off.

Not done yet: a first real run (it waits for the Hugging Face login above). Both models
are under the LTX-2 Community License; check it before any use beyond this POC.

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
- Finding a shot's camera track and Unreal take uses this app's own naming rule
  (`<plate>_mosys.fbx`, the clip's "Take" value). Whisper's real rule for those two is not
  known. A job stops with the missing file names when they are not found.

### Stage takes named the way Whisper names them

When the clip on V1 is a composite made on stage, such as
`.../CAM A/COMP/BEKASI_AI_CAM1-COMP-A001_0004.mov`, the adapter finds the other layers of
the same take (`backend/src/vp_studio/domain/whisper_naming.py`):

| Layer | How it is found |
| --- | --- |
| Matte | same name with `COMP` swapped for `MATTE`, in the folder and the file name |
| Stage background (Lumen) | same name with `COMP` swapped for `BG` |
| Camera original (the plate) | the clip in the `RAW` folder beside it that covers the cut's timecode. It has the camera's own name, so it cannot be found by name |

The rule is the one in Whisper's own Resolve scripts and matches the stage test delivered
on 4 Dec 2026. The result goes on the track above and V1 is left as it is. A V1 clip that
is not named this way is treated as the plate itself, with `<plate>_matte.mov` beside it.
The clip's "Start TC" property and its offset into the file give the cut's timecode; both
are unconfirmed on a real Resolve.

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
  nothing. "Open on timeline" replaces the timeline and clears all jobs. "Reset changes" clears
  the jobs, marks and results and puts the shots back as they were right after the folder
  was opened. With no folder open it goes back to the demo timeline.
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

## The POC folder: only what the pipeline and the demo use

`samples/POC_Bekasi` is the folder to demo with. The "Use the POC folder" link in the
"Open shot folder" dialog opens it. It holds five shots:

| Shot | How far it runs |
| --- | --- |
| `A_A002_0024`, `B_B001_0004` | From "Create keyframe" to a result on V2 |
| `A_CAM1_t4`, `A_CAM1_t5` (stage takes) | The keyframe step only: there is no path-traced video to propagate |
| `B_CAM1_t2` (stage take) | Stops at keyframe generation: there is no path-traced still |

A shot that runs end to end holds these files; the stage takes hold the same ones minus
the path-traced files they lack.

| File | What it is | Used by |
| --- | --- | --- |
| `plate/<shot>_plate.mov` | The filmed foreground | The composite |
| `matte/<shot>_matte.mov` | Where the foreground is | The composite |
| `lumen/<shot>_lumen.mov` | The original background video | Both models |
| `keyframe/<...>_lumen.png` | The original background at the keyframe's frame | Keyframe generation |
| `keyframe/<...>_pathtrace.png` | Path-traced still of that frame | Handed back as the keyframe model's output until the model is connected |
| `pathtrace/<shot>_pathtrace.mov` | Path-traced video of the shot | Handed back as the propagation model's output until the model is connected |
| `shot.json` | Frame rate, length, which frame the keyframe shows | Reading the shot |

Left out, because neither model nor the composite reads it: depth, normals, the camera
track, the Unreal render info, the on-set comp, the stage reference and the extra stills.
Length and format are not given anywhere: the app reads them from the plate file.

It is built from a full delivery by copying files as they are:

```bash
python tools/poc/build_minimal_poc.py --source samples/Bekasi_BPJS_2shots_20261130 --out samples/POC_Bekasi
```

The script refuses a shot that lacks any of the six files, since it could not run end to
end. The three stage takes lack path-traced files, so they are added with `--partial`,
which takes a shot without its path-traced still or video:

```bash
python tools/poc/build_minimal_poc.py --partial --source samples/Whisper_POC_Bekasi --out samples/POC_Bekasi --shots A_CAM1_t4 A_CAM1_t5 B_CAM1_t2
```

## The larger folder with the stage takes

`tools/poc/build_poc.py` builds one folder that shows the whole flow on real footage:

- **Stage takes** cut from Whisper's rushes, kept in Whisper's own layout
  (`CAM A/RAW`, `MATTE`, `BG`, `COMP`). Each layer is cut around the frame Whisper's
  technical appendix sheet gives for it, so all four show the same instant. The stage
  background is used as the Lumen video and the delivered path-traced still as the keyframe.
- **Finished shots** that also have a path-traced video, linked in beside them, so the
  result of the model can be shown.

```bash
python tools/poc/build_poc.py \
  --rushes samples/rushes/Bekasi_e2e_20261201 \
  --sheet  "<...>/Bekasi_e2e_technical_appendix_04-12-2026.xlsx" \
  --stills "<...>/whisper-virtualproduction-12-04-2026" \
  --takes  A_CAM1_t4 A_CAM1_t5 B_CAM1_t2 \
  --finished samples/Bekasi_BPJS_2shots_20261130 \
  --out    samples/Whisper_POC_Bekasi
```

What the tool and the app work out for a stage take:

- **Alignment.** The four rush files of a take start on different frames. Each file's own
  timecode agrees with the frame the sheet gives (checked on A CAM1 t4), so the cut clips
  show the same instant on every layer.
- **Screen colour.** The 1 Dec stage test was shot on blue. The tool reads the colour from
  the plate and writes it to the shot's info file; the app then holds blue to 1.14 x green
  (the limit in Whisper's keying notes) instead of removing green spill.
- **Matte.** The stage matte carries floor shadows and screen falloff as grey. Laid over
  the background as they are, they wash it blue, so greys near white are taken as
  background. The actors' cast shadows are lost in this plain composite.
- **Camera.** A stage take holds its own tracked camera inside the Unreal take, so
  pre-flight accepts "recorded inside the Unreal take" in place of a camera track file.
- **Depth and normals.** None are delivered for stage takes; the app says so.

To add a take: download its four rush files into the same layout, add its id to
`--takes` and run the tool again. Then use "Open shot folder" on the output folder.

A stage take has no finished background, because that is what the model returns. Sending
one runs every step up to the model and then stops there with "The model has not returned
a background for this shot yet", instead of showing an invented result. A take without a
path-traced still (medium takes) shows "PT keyframe" missing in pre-flight until one is
imported.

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
of the keyframe and the delivery format. For a shot folder this is real: the background
video given to the model is the folder's own.

The video model (LTX Ripple) is given two things: the keyframe and the original background
video. It is not given depth, normals, the plate or the matte; the plate and matte return at
the recomposite. While "Propagate look" runs, the viewer shows those two inputs beside the
frames as they arrive.

## What the screen leaves out

The app does not show which parts are placeholders. The captions that say so under the
viewer and the review player, the notes in the folder dialog, the "Test a failure" switch
and the placeholder list on the Pipeline screen are hidden. Nothing else changes: the models
are placeholders until they are connected, the screen only does not say it.

For development, open the app with `?notes=1` to show those notes in that browser tab, and
`?notes=0` to hide them again.

Figures that are invented (turnaround per shot, the quality score) are left out of the
Jobs screen unless the notes are shown, and the quality stage shows its description instead of its value.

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

Only what the two models and the compositing use is needed. The Inspector on the Timeline
screen lists every input for the selected shot.

| Input | Needed? | Used by |
| --- | --- | --- |
| Plate | Needed | The composite |
| Matte | Needed | The composite |
| Background video (the Lumen render) | Needed | Both models |
| Length (from plate), Format (from plate) | Needed, but nothing to give: the app reads them from the plate file with `ffprobe` | The delivery checks and the placement on V2 |
| PT keyframe (your own still) | Optional | Only when "My own path-traced still" is chosen |
| Unreal take | Optional | Nothing: neither model nor the composite reads it |
| Camera track | Optional | Nothing: neither model nor the composite reads it |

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

## A shot goes in three steps, and you decide between them

1. **Create keyframe.** "Create keyframe" in the Send panel reads the shot, finds its layers,
   renders Lumen and makes the keyframe. The job then stops ("Check the keyframe") and the
   Viewer shows the keyframe next to the Lumen frame it was made from.
2. **Propagate.** If the keyframe is good, "Good: propagate" carries its look over every
   frame, runs the delivery checks, composites and places the result on V2. If it is not
   good, "Not good: upload my own PT keyframe" takes a path-traced still from your computer.
   The job keeps waiting and shows that still, so it can be checked before propagating. The
   still is taken to show the same frame as the keyframe it replaces, unless its file name
   carries a timecode.
3. **Relight foreground, optional.** Once the result is on V2, "Relight the foreground" (in
   the Viewer, the job and the Review screen) is for a good background whose actors do not
   sit in it. The foreground is relit, composited again, and the new composite replaces the
   result on V2 under the same version. If the relight fails or is cancelled, the earlier
   result stays on V2 and stays reviewable.

- A job that waits on its keyframe holds no worker and can be cancelled.
- The time a job spends waiting for a person is not counted as processing time.
- **Simulated today:** the relight step makes no picture, so the composite on screen does not
  change after it.
- `VPS_STEP_BY_STEP=false` runs every shot straight through to V2 with no stop, as before.
- The API calls are `POST /api/jobs/{id}/propagate`, `PUT /api/jobs/{id}/keyframe` (the
  body is the file) and `POST /api/jobs/{id}/relight-foreground`.

## The keyframe: made by TraceLift, or your own still

The video model spreads the look of one physically correct frame over the whole shot. That
frame can come from two places, chosen in the Send panel:

- **TraceLift keyframe** (the default). The keyframe model (Qwen Image Edit) is given one
  frame of the original background and returns it as an image with a path-traced look.
  Nothing is imported and no path tracer runs.
  The frame it lifts is the one the shot folder names as the keyframe frame, or frame 1.
- **My own path-traced still.** One still per shot, imported as described below. This app is
  not connected to Unreal, so it cannot render that frame itself.

**While TraceLift is simulated**, it makes no picture. For a shot that has a path-traced still
(from its folder or imported), that still is handed back as TraceLift's output, because it is
the picture the model is trained to produce for that frame. A shot with real footage and no
such still stops at the keyframe step with "TraceLift has not returned a keyframe for this
shot yet", instead of showing an invented one. On the demo timeline, which has no files, the
step only names the file it would write.

In pre-flight, a shot without its own still is no longer blocked: the "PT keyframe" line
shows "None given. TraceLift makes it." It blocks only when "My own path-traced still" is
chosen.

- **Import** on the "PT keyframe" line of the Inspector takes a PNG, JPEG, WebP, EXR or TIFF
  file, up to 256 MB. "Change" replaces it and "Remove" takes it away.
- **Which frame it shows** is typed in the Frame field, counted from 1. When the field is
  empty, the frame is read from a timecode in the file name, such as
  `B_B001_0004_keyframe_09-21-12-15_pathtrace.png`. Without one, frame 1 is used.
- A picture whose shape differs from the shot's is refused (needs `ffprobe`).
- In a shot folder, a file in `05_keyframe` with "path" in its name is taken as the keyframe.
- A shot from a folder or from Resolve cannot be sent with "My own path-traced still" until
  it has one. "TraceLift keyframe" needs no import.
- On the demo timeline the still is not required for either choice.
- The Keyframe view shows the imported picture when a browser can display it (not EXR or TIFF).

Imported files are kept in `var/uploads/keyframes` (`VPS_UPLOAD_DIR`) and are deleted by
"Reset changes". What is not checked: that the picture really is path traced, that it matches
the Lumen render of that frame, and that its light matches. The model is simulated, so the
keyframe is recorded in the job but does not change any picture yet.

### Choosing the frame the keyframe is made from

The timeline has a row named **KF Keyframe**. Each shot has a marker on the frame its
keyframe is generated from; until you choose, that is frame 0. Frames are counted from 0
everywhere in the app, so a 125-frame shot has frames 0 to 124. Drag along
the shot, or click, to choose another frame: the original background at that frame is
shown while you drag. With the marker in focus, the arrow keys move it by one frame, and
by ten with Shift. The frame cannot be moved while the shot is being processed: cancel
the job first.

A still of your own stays tied to its own frame. The chosen frame only says where
TraceLift makes its keyframe (`PATCH /api/timeline/clips/{id}/keyframe-frame`).

### How long the keyframe took

The "Create keyframe" step of a job shows the measured time the model took to generate
that keyframe, in place of a reported estimate, and the keyframe decision says it too
("Made by TraceLift in 49.8 s"). The figure is the model's own work on the keyframe:
the keyframe service reports it as `seconds`. Time spent waiting for the model's turn or
loading it is shown beside it as "With waiting and loading" when it adds a second or
more. A model that does not report `seconds` gets the time of the whole call instead.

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
