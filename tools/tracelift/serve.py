"""A small service around the keyframe model, for a GPU machine that the app is not on.

The app (on another machine) sends the Lumen frame, asks for a keyframe, follows the job and
fetches the image. The model stays loaded between keyframes; it is loaded again only when
a shot needs another scene's LoRA. One keyframe is made at a time.

    PUT    /v1/tracelift/files/<name>      body: the file            -> {"path": "<name>"}
    GET    /v1/tracelift/files/<name>      -> the file
    POST   /v1/tracelift/keyframes         {"set_name", "background_image": "<name>", ...}
                                           -> {"id": "..."}
    GET    /v1/tracelift/keyframes/<id>    -> {"state", "progress", "message",
                                               "output": {"path": "<name>", "frame_index",
                                                          "seconds", "load_seconds"},
                                               "error"}
    DELETE /v1/tracelift/keyframes/<id>    forget a job that has not started
    GET    /health                         -> {"ok": true, "loaded": "<lora>",
                                               "model": "gpu"|"memory"|"none"}
    POST   /release                        park the model (another model needs the GPU)
    POST   /warm                           get the model onto the GPU now, before a job

Speed: with --preload the model is loaded at start (the scene used last, else the first
listed). After each keyframe the GPU is handed to the propagation model (its /warm), and
after each propagation it comes back, so neither step waits for a model switch.

It listens on 127.0.0.1 only: reach it through an SSH tunnel. If TRACELIFT_API_KEY is set,
every call must carry ``Authorization: Bearer <key>``. Standard library only, so it runs in
the model's environment as it is.

    python serve.py --loras <dir with loras.json and loras/> [--models ~/models]
        [--work ./work] [--port 8765]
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

import run_keyframe

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpu_turn import GpuTurn, free_gpu_memory, hand_over, keep_copy, move_pipeline

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
_LOADING = 0.1  # the share of the bar before the first denoising step
_WARM = "warm"  # in the work queue: get the model onto the GPU, no job


class Service:
    def __init__(
        self,
        loras: str,
        models: str,
        work: str,
        key: str,
        peers: list[str] | None = None,
        preload: bool = False,
    ) -> None:
        self.loras, self.models, self.work, self.key = loras, models, work, key
        self.preload = preload
        self.turn = GpuTurn("keyframe", peers or [])
        os.makedirs(work, exist_ok=True)
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.pending: queue.Queue[str] = queue.Queue()
        self.pipe, self.loaded = None, ""
        self.parked = False  # the model is in the computer's memory, not on the GPU
        threading.Thread(target=self._work, daemon=True).start()

    def file(self, name: str) -> str:
        if not _NAME.match(name):
            raise ValueError(
                "File names may hold letters, digits, dots, dashes and underscores."
            )
        return os.path.join(self.work, name)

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

    def _set(self, job_id: str, **changes) -> None:
        with self.lock:
            self.jobs[job_id].update(changes)

    def release(self) -> None:
        """Another service needs the GPU: park the model in the computer's memory. It goes
        back to the GPU in seconds when its turn comes, instead of a reload from disk."""
        if self.pipe is not None and not self.parked:
            move_pipeline(self.pipe, "cpu")
            self.parked = True
        free_gpu_memory()

    def drop(self) -> None:
        """Forget the model altogether (another scene's LoRA is needed)."""
        self.pipe, self.loaded, self.parked = None, "", False
        free_gpu_memory()

    def _lora_for(self, set_name: str) -> str:
        with open(os.path.join(self.loras, "loras.json"), encoding="utf-8") as listing:
            file_name = json.load(listing).get(set_name) if set_name else None
        if not file_name:
            raise run_keyframe.Refused(
                f"No LoRA is listed for this shot's set ('{set_name or 'not known'}'). "
                "There is one LoRA per scene."
            )
        return os.path.join(self.loras, "loras", file_name)

    def _default_lora(self) -> str:
        """The LoRA to have ready before a job names one: the scene used last, else the
        first one listed. Notes in loras.json (keys starting with "_") are not LoRAs."""
        last = os.path.join(self.work, "last_lora")
        if os.path.isfile(last):
            with open(last, encoding="utf-8") as file:
                path = file.read().strip()
            if os.path.isfile(path):
                return path
        with open(os.path.join(self.loras, "loras.json"), encoding="utf-8") as listing:
            listed = json.load(listing)
        for key, name in listed.items():
            path = os.path.join(self.loras, "loras", str(name))
            if not key.startswith("_") and os.path.isfile(path):
                return path
        return ""

    def warm(self) -> None:
        """Get the model onto the GPU now, unless jobs are waiting (they will anyway)."""
        if self.pending.empty():
            self.pending.put(_WARM)

    def _ready(self, lora: str, say) -> float:
        """The model with this LoRA, on the GPU. Returns the seconds it took."""
        started = time.monotonic()
        if lora != self.loaded:
            # Another scene: the LoRA is part of the loaded model, so load a clean one.
            self.drop()
            self.pipe = run_keyframe.load_pipeline(lora, self.models, say=say)
            self.loaded = lora
            say("PHASE Keeping a copy of the model in memory")
            keep_copy(self.pipe)
            with open(os.path.join(self.work, "last_lora"), "w", encoding="utf-8") as f:
                f.write(lora)
        elif self.parked:
            say("PHASE Moving the model back to the GPU")
            move_pipeline(self.pipe, "cuda")
            self.parked = False
        else:
            return 0.0
        return time.monotonic() - started

    def _warm_now(self, why: str) -> None:
        lora = self.loaded or self._default_lora()
        if not lora:
            return
        with self.turn.taken():
            seconds = self._ready(lora, lambda *a: None)
        if seconds:
            print(f"Keyframe model on the GPU {why} in {seconds:.0f} s", flush=True)

    def _work(self) -> None:
        if self.preload:
            try:
                self._warm_now("ahead of the first job")
            except Exception as error:  # noqa: BLE001  a failed preload only means a slower first job
                print(f"Preloading the keyframe model failed: {error}", flush=True)
        while True:
            job_id = self.pending.get()
            if job_id == _WARM:
                try:
                    self._warm_now("before the next keyframe")
                except Exception as error:  # noqa: BLE001  the next job loads it instead
                    print(f"Warming the keyframe model failed: {error}", flush=True)
                continue
            if self.status(job_id)["state"] != "queued":
                continue
            try:
                with self.turn.taken():
                    self._run(job_id)
                if self.pending.empty():
                    # The user looks at the keyframe next, then propagates it.
                    hand_over(self.turn.others)
            except run_keyframe.Refused as error:
                self._set(job_id, state="failed", error=str(error))
            except Exception as error:  # noqa: BLE001 - the service must outlive a bad job
                self._set(
                    job_id, state="failed", error=f"{type(error).__name__}: {error}"
                )

    def _run(self, job_id: str) -> None:
        body = self.jobs[job_id]["body"]

        def say(kind: str, *rest: object) -> None:
            if kind == "STEP":
                step, total = int(rest[0]), int(rest[1])
                fraction = _LOADING + (0.98 - _LOADING) * step / max(total, 1)
                self._set(job_id, progress=fraction, message=f"Step {step} of {total}")
            else:
                self._set(job_id, message=str(kind).removeprefix("PHASE "))

        self._set(job_id, state="running", progress=0.02, message="Starting")
        lora = self._lora_for(str(body.get("set_name") or ""))
        source = self.file(os.path.basename(str(body.get("background_image") or "")))
        load_seconds = self._ready(lora, say)
        name = f"{job_id}_keyframe.png"
        started = time.monotonic()
        run_keyframe.generate(self.pipe, source, self.file(name), say=say)
        # "seconds" is the model's own work on this keyframe: no queue, no loading.
        output = {
            "path": name,
            "frame_index": body.get("frame_index"),
            "seconds": round(time.monotonic() - started, 1),
            "load_seconds": round(load_seconds, 1),
        }
        self._set(
            job_id, state="succeeded", progress=1.0, message="Done", output=output
        )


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

        def _body(self) -> bytes:
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        def _parts(self) -> list[str]:
            return [part for part in self.path.split("?")[0].split("/") if part]

        def do_GET(self) -> None:
            parts = self._parts()
            if parts == ["health"]:
                self._json(
                    200,
                    {
                        "ok": True,
                        "loaded": os.path.basename(service.loaded),
                        "model": "none"
                        if service.pipe is None
                        else "memory"
                        if service.parked
                        else "gpu",
                    },
                )
                return
            if not self._allowed():
                return
            if parts[:3] == ["v1", "tracelift", "keyframes"] and len(parts) == 4:
                status = service.status(parts[3])
                self._json(200, status) if status else self._json(
                    404, {"error": "No such job."}
                )
            elif parts[:3] == ["v1", "tracelift", "files"] and len(parts) == 4:
                try:
                    with open(service.file(parts[3]), "rb") as file:
                        data = file.read()
                except (OSError, ValueError):
                    self._json(404, {"error": "No such file."})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self._json(404, {"error": "Not found."})

        def do_PUT(self) -> None:
            parts = self._parts()
            if not self._allowed():
                return
            if parts[:3] != ["v1", "tracelift", "files"] or len(parts) != 4:
                self._json(404, {"error": "Not found."})
                return
            try:
                target = service.file(parts[3])
            except ValueError as error:
                self._json(400, {"error": str(error)})
                return
            with open(target, "wb") as file:
                file.write(self._body())
            self._json(200, {"path": parts[3]})

        def do_POST(self) -> None:
            if not self._allowed():
                return
            if self._parts() == ["release"]:
                service.release()
                self._json(200, {})
                return
            if self._parts() == ["warm"]:
                service.warm()
                self._json(200, {})
                return
            if self._parts() != ["v1", "tracelift", "keyframes"]:
                self._json(404, {"error": "Not found."})
                return
            try:
                body = json.loads(self._body() or b"{}")
            except ValueError:
                self._json(400, {"error": "The request is not JSON."})
                return
            self._json(200, {"id": service.submit(body)})

        def do_DELETE(self) -> None:
            parts = self._parts()
            if not self._allowed():
                return
            if parts[:3] == ["v1", "tracelift", "keyframes"] and len(parts) == 4:
                service.forget(parts[3])
            self._json(200, {})

    return Handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--loras", required=True, help="folder with loras.json and loras/"
    )
    parser.add_argument("--models", default=os.path.expanduser("~/models"))
    parser.add_argument(
        "--work", default="work", help="where frames and keyframes are kept"
    )
    parser.add_argument("--port", type=int, default=8765)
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
        args.loras,
        args.models,
        args.work,
        os.environ.get("TRACELIFT_API_KEY", ""),
        args.peer,
        preload=args.preload,
    )
    print(f"Keyframe service on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), handler(service)).serve_forever()
