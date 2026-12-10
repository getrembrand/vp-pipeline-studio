"""A small service around the propagation model (LTX-2.5 with the LTX Ripple LoRA).

It runs on the GPU machine, beside the app, and reads and writes the same disk: a job
names the keyframe and the original background video by their paths, and the answer names
the new video by its path. One shot is made at a time. The model stays loaded between
shots until another model service needs the GPU (see ``tools/gpu_turn.py``).

    POST   /v1/propagations        {"shot", "keyframe": {"path", "frame_index"},
                                    "background_video", "resolution": {"width", "height"},
                                    "colourspace"}
                                   -> {"id": "..."}
    GET    /v1/propagations/<id>   -> {"state", "progress", "message", "error",
                                       "output": {"path", "frame_count", "fps", "width",
                                                  "height", "seconds", "load_seconds"}}
    DELETE /v1/propagations/<id>   forget a job that has not started
    POST   /release                park the model (another model needs the GPU)
    POST   /warm                   get the model onto the GPU now, before a job
    GET    /health                 -> {"ok": true, "loaded": true|false,
                                       "model": "gpu"|"memory"|"none"}

Speed: with --preload the model is loaded at start. After each propagation the GPU is
handed back to the keyframe model (its /warm), since a new shot starts with a keyframe.

``resolution`` is the size to deliver; without it the video's own size is kept.
``colourspace`` "Untagged" asks for a file without colour tags.
It listens on 127.0.0.1 only. If RIPPLE_API_KEY is set, every call must carry
``Authorization: Bearer <key>``. Standard library only, plus the runner beside it.

    python serve.py --lora <LTX25_Ripple_v11.safetensors> [--models ~/models]
                    [--work ./work] [--port 8766] [--peer http://127.0.0.1:8765]
"""

import argparse
import json
import os
import queue
import re
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import run_propagation

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpu_turn import GpuTurn, free_gpu_memory, hand_over, keep_copy, move_pipeline

_LOADING = 0.1  # the share of the bar before the first denoising step
_WRITING = 0.95  # where the bar stands while the video is written
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
_WARM = "warm"  # in the work queue: get the model onto the GPU, no job


class Service:
    def __init__(
        self,
        lora: str,
        models: str,
        work: str,
        key: str,
        peers: list[str] | None = None,
        preload: bool = False,
    ) -> None:
        self.lora, self.models, self.work, self.key = lora, models, work, key
        self.preload = preload
        os.makedirs(work, exist_ok=True)
        self.turn = GpuTurn("propagation", peers or [])
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.pending: queue.Queue[str] = queue.Queue()
        self.pipe = None
        self.parked = False  # the model is in the computer's memory, not on the GPU
        threading.Thread(target=self._work, daemon=True).start()

    def submit(self, body: dict) -> str:
        job_id = uuid.uuid4().hex[:12]
        job = {
            "state": "queued",
            "progress": 0.0,
            "message": "Waiting for the GPU",
            "body": body,
        }
        with self.lock:
            self.jobs[job_id] = job
        self.pending.put(job_id)
        return job_id

    def status(self, job_id: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(job_id)
            return {k: v for k, v in job.items() if k != "body"} if job else None

    def forget(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if job and job["state"] == "queued":
                job["state"] = "cancelled"

    def release(self) -> None:
        """Another service needs the GPU: park the model in the computer's memory. It goes
        back to the GPU in seconds when its turn comes, instead of a reload from disk. The
        text encoder lives in memory anyway. A model loaded the small-GPU way (offload)
        manages its own placement, so it is forgotten instead."""
        if self.pipe is not None and not self.parked:
            if getattr(self.pipe, "ripple_offload", False):
                self.pipe = None
            else:
                self._move("cpu")
                self.parked = True
        free_gpu_memory()

    def _move(self, device: str) -> None:
        move_pipeline(self.pipe, device, skip=("text_encoder",))
        upsampler = getattr(self.pipe, "ripple_upsampler", None)
        if upsampler is not None:
            move_pipeline(upsampler.latent_upsampler, device)

    def _set(self, job_id: str, **changes) -> None:
        with self.lock:
            self.jobs[job_id].update(changes)

    def warm(self) -> None:
        """Get the model onto the GPU now, unless jobs are waiting (they will anyway)."""
        if self.pending.empty():
            self.pending.put(_WARM)

    def _ready(self, say) -> float:
        """The model on the GPU. Returns the seconds it took."""
        started = time.monotonic()
        if self.pipe is None:
            self.pipe = run_propagation.load_pipeline(self.models, self.lora, say=say)
            self.parked = False
            say("PHASE Keeping a copy of the model in memory")
            if not getattr(self.pipe, "ripple_offload", False):
                keep_copy(self.pipe, skip=("text_encoder",))
        elif self.parked:
            say("PHASE Moving the model back to the GPU")
            self._move("cuda")
            self.parked = False
        else:
            return 0.0
        return time.monotonic() - started

    def _warm_now(self, why: str) -> None:
        with self.turn.taken():
            seconds = self._ready(lambda *a: None)
        if seconds:
            print(f"Propagation model on the GPU {why} in {seconds:.0f} s", flush=True)

    def _work(self) -> None:
        if self.preload:
            try:
                self._warm_now("ahead of the first job")
            except Exception as error:  # noqa: BLE001  a failed preload only means a slower first job
                print(f"Preloading the propagation model failed: {error}", flush=True)
            # Loaded and parked: the first step of a shot is a keyframe, so that model
            # gets the GPU.
            hand_over(self.turn.others)
        while True:
            job_id = self.pending.get()
            if job_id == _WARM:
                try:
                    self._warm_now("before the next propagation")
                except Exception as error:  # noqa: BLE001  the next job loads it instead
                    print(f"Warming the propagation model failed: {error}", flush=True)
                continue
            if self.status(job_id)["state"] != "queued":
                continue
            try:
                with self.turn.taken():
                    self._run(job_id)
                if self.pending.empty():
                    # The next shot starts with a keyframe.
                    hand_over(self.turn.others)
            except run_propagation.Refused as error:
                self._set(job_id, state="failed", error=str(error))
            except Exception as error:  # noqa: BLE001  the job must end, whatever went wrong
                self._set(
                    job_id, state="failed", error=f"{type(error).__name__}: {error}"
                )

    def _run(self, job_id: str) -> None:
        body = self.jobs[job_id]["body"]

        def say(kind: object, *rest: object) -> None:
            if kind == "STEP":
                step, total = int(rest[0]), int(rest[1])
                fraction = _LOADING + (_WRITING - _LOADING) * step / max(total, 1)
                self._set(job_id, progress=fraction, message=f"Step {step} of {total}")
            elif kind != "DONE":
                self._set(job_id, message=str(kind).removeprefix("PHASE "))

        self._set(job_id, state="running", progress=0.02, message="Starting")
        keyframe = body.get("keyframe") or {}
        video, picture = (
            str(body.get("background_video") or ""),
            str(keyframe.get("path") or ""),
        )
        for label, path in (("background video", video), ("keyframe", picture)):
            if not os.path.isfile(path):
                raise run_propagation.Refused(
                    f"The {label} is not on this machine: {path or 'no path was given'}."
                )
        load_seconds = self._ready(say)
        size = body.get("resolution") or {}
        shot = _SAFE.sub("_", str(body.get("shot") or "shot"))
        made = run_propagation.propagate(
            self.pipe,
            video,
            picture,
            os.path.join(self.work, f"{job_id}_{shot}_bg.mov"),
            keyframe_frame=int(keyframe.get("frame_index") or 0),
            out_size=(int(size["width"]), int(size["height"])) if size else None,
            # A shot whose plate carries no colourspace tag gets a new video without one.
            tagged=str(body.get("colourspace") or "") not in ("Untagged", "Unknown"),
            say=say,
        )
        made["load_seconds"] = round(load_seconds, 1)
        # One line per shot in the log, with how busy the machine was: a slow shot can
        # then be told apart from a busy machine.
        times = {k: v for k, v in made.items() if k.endswith("seconds")}
        print(
            f"{time.strftime('%H:%M:%S')} {shot}: {times} machine load "
            f"{os.getloadavg()[0]:.1f}",
            flush=True,
        )
        self._set(job_id, state="succeeded", progress=1.0, message="Done", output=made)


def handler(service: Service) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:  # the job states say enough
            return

        def _json(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _allowed(self) -> bool:
            if (
                not service.key
                or self.headers.get("Authorization") == f"Bearer {service.key}"
            ):
                return True
            self._json(401, {"error": "A valid key is needed."})
            return False

        def _parts(self) -> list[str]:
            return [part for part in self.path.split("?")[0].split("/") if part]

        def do_GET(self) -> None:
            parts = self._parts()
            if parts == ["health"]:
                where = (
                    "none"
                    if service.pipe is None
                    else "memory"
                    if service.parked
                    else "gpu"
                )
                self._json(
                    200,
                    {"ok": True, "loaded": service.pipe is not None, "model": where},
                )
            elif not self._allowed():
                return
            elif parts[:2] == ["v1", "propagations"] and len(parts) == 3:
                status = service.status(parts[2])
                self._json(200, status) if status else self._json(
                    404, {"error": "No such job."}
                )
            else:
                self._json(404, {"error": "Not found."})

        def do_POST(self) -> None:
            if not self._allowed():
                return
            parts = self._parts()
            if parts == ["release"]:
                service.release()
                self._json(200, {})
                return
            if parts == ["warm"]:
                service.warm()
                self._json(200, {})
                return
            if parts != ["v1", "propagations"]:
                self._json(404, {"error": "Not found."})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                self._json(400, {"error": "The request is not JSON."})
                return
            self._json(200, {"id": service.submit(body)})

        def do_DELETE(self) -> None:
            parts = self._parts()
            if not self._allowed():
                return
            if parts[:2] == ["v1", "propagations"] and len(parts) == 3:
                service.forget(parts[2])
            self._json(200, {})

    return Handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lora", required=True, help="the LTX Ripple LoRA file")
    parser.add_argument("--models", default=os.path.expanduser("~/models"))
    parser.add_argument(
        "--work", default="work", help="where the new videos are written"
    )
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="address to listen on; 0.0.0.0 inside a cluster, where a Service reaches it",
    )
    parser.add_argument(
        "--peer", action="append", default=[], help="another model service on this GPU"
    )
    parser.add_argument(
        "--preload", action="store_true", help="load the model at start, before any job"
    )
    args = parser.parse_args()
    service = Service(
        args.lora,
        args.models,
        args.work,
        os.environ.get("RIPPLE_API_KEY", ""),
        args.peer,
        preload=args.preload,
    )
    print(f"Propagation service on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), handler(service)).serve_forever()
