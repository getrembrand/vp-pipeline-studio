"""One GPU, several model services: whose turn is it?

The keyframe model and the propagation model do not fit in the GPU's memory together, and
each runs in its own service. A service takes the turn for the length of one job. When the
turn last belonged to another service, that one is first told to unload its model. A
service that keeps the turn keeps its model loaded, so a run of keyframes loads once.

The turn is a file lock, so it holds between processes. Standard library only (PyTorch
is used by ``move_pipeline`` when it is there).
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import urllib.request
from collections.abc import Iterator

LOCK_FILE = os.environ.get("VP_GPU_TURN_FILE", "/tmp/vp_gpu_turn")


class GpuTurn:
    def __init__(
        self, name: str, others: list[str], lock_file: str = LOCK_FILE
    ) -> None:
        """``others`` are the base addresses of the other services, each with ``/release``."""
        self.name, self.others, self.lock_file = name, others, lock_file

    @contextlib.contextmanager
    def taken(self) -> Iterator[None]:
        with open(self.lock_file, "a+", encoding="utf-8") as turn:
            fcntl.flock(turn, fcntl.LOCK_EX)  # waits while another service works
            try:
                turn.seek(0)
                if turn.read().strip() != self.name:
                    for address in self.others:
                        self._ask_to_release(address)
                    turn.seek(0)
                    turn.truncate()
                    turn.write(self.name)
                    turn.flush()
                yield
            finally:
                fcntl.flock(turn, fcntl.LOCK_UN)

    @staticmethod
    def _ask_to_release(address: str) -> None:
        request = urllib.request.Request(
            f"{address.rstrip('/')}/release", data=b"{}", method="POST"
        )
        # A service that is not running holds no memory, so a failed call is fine.
        try:
            urllib.request.urlopen(request, timeout=120).close()
        except OSError as error:
            print(f"{address} did not release the GPU: {error}", flush=True)


def hand_over(others: list[str]) -> None:
    """This service is done for now: ask the other services to get their model onto the
    GPU (``/warm``), so the next step does not wait for the switch. The call returns at
    once; the switch happens in the background, while the user looks at the result."""
    for address in others:
        request = urllib.request.Request(
            f"{address.rstrip('/')}/warm", data=b"{}", method="POST"
        )
        with contextlib.suppress(OSError):
            urllib.request.urlopen(request, timeout=5).close()


def free_gpu_memory() -> None:
    """After a model was dropped: hand its memory back to the GPU."""
    import gc

    gc.collect()
    try:
        import torch

        torch.cuda.empty_cache()
    except ImportError:
        pass


def _modules(pipe, skip: tuple[str, ...] = ()):
    import torch

    if isinstance(pipe, torch.nn.Module):
        return [pipe]
    parts = (getattr(pipe, "components", None) or {}).items()
    return [
        m for name, m in parts if name not in skip and isinstance(m, torch.nn.Module)
    ]


def _tensors(modules):
    seen: set[int] = set()
    for module in modules:
        for tensor in (*module.parameters(), *module.buffers()):
            if id(tensor) not in seen:
                seen.add(id(tensor))
                yield tensor


def keep_copy(pipe, skip: tuple[str, ...] = ()) -> None:
    """Keep a copy of a loaded model's weights in the computer's memory, page-locked.

    The weights never change while pictures are made, so the copy stays right. With it,
    giving up the GPU is only dropping the GPU's copy (no time), and coming back is one
    fast copy from locked memory (seconds). Made once, after the model is loaded."""
    try:
        import torch
    except ImportError:
        return
    for tensor in _tensors(_modules(pipe, skip)):
        if tensor.device.type == "cuda" and getattr(tensor, "vp_home", None) is None:
            try:
                tensor.vp_home = tensor.data.to("cpu").pin_memory()
            except (
                RuntimeError
            ):  # memory cannot be locked here: a plain copy still helps
                tensor.vp_home = tensor.data.to("cpu")
    torch.cuda.synchronize()


def move_pipeline(pipe, device: str, skip: tuple[str, ...] = ()) -> None:
    """Move a loaded model to ``device`` ("cpu" or "cuda"), part by part.

    Parking a model in the computer's memory while another model has the GPU, and moving it
    back, takes seconds; loading it again from disk takes about a minute. ``skip`` names
    parts that stay where they are (a text encoder kept in memory, for instance).
    A weight with a kept copy (``keep_copy``) is not moved: parking points it at the copy,
    and coming back copies from it.
    """
    try:
        import torch
    except ImportError:  # no PyTorch here (the app's tests): there is nothing to move
        return
    modules = _modules(pipe, skip)
    rest = False
    for tensor in _tensors(modules):
        home = getattr(tensor, "vp_home", None)
        if home is None:
            rest = True
        elif device == "cpu":
            tensor.data = home
        else:
            tensor.data = home.to(device, non_blocking=True)
    if rest:  # weights without a kept copy go the ordinary way
        for module in modules:
            for tensor in _tensors([module]):
                if (
                    getattr(tensor, "vp_home", None) is None
                    and tensor.device.type != device
                ):
                    tensor.data = tensor.data.to(device)
    if device != "cpu":
        torch.cuda.synchronize()
