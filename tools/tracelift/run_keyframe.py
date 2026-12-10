"""Keyframe generation for one frame: a Lumen frame in, a path-traced-looking image out.

Runs one of the per-scene Qwen-Image-2.1 LoRAs. This is ``run_lora.py`` (the code shared by
the model team, kept next to this file unchanged) for a single image, with the same
inference: fixed prompt, 40 steps, seed 0, CFG 1, at the model's 1920x1056. The input is
resized to that size (the eval cut it instead) and the keyframe is written at the input's own size.

The app starts this script in the model's own Python environment (see ``setup.sh``) and
reads the lines it prints:

    PHASE <text>      what is happening now
    STEP <i> <n>      denoising step i of n
    DONE <path>       the image was written

Needs one NVIDIA GPU with at least 48 GB (A100 80 GB tested by the model team).

    python run_keyframe.py --lora <file.safetensors> --input <lumen.png> --out <keyframe.png>
        [--models <dir holding Qwen/Qwen-Image-2.1>] [--steps 40] [--seed 0]

``serve.py`` next to this file uses the same two functions, ``load_pipeline`` and
``generate``, and keeps the model loaded between keyframes.
"""

import argparse
import inspect
import os
import sys

H, W = 1056, 1920
MIN_GPU_GB = 48
# The prompt used in training.
PROMPT = (
    "Re-render this image with physically accurate path-traced lighting. "
    "Keep the scene, geometry, materials and camera exactly the same."
)
REPO = "Qwen/Qwen-Image-2.1"


def say(*parts: object) -> None:
    print(*parts, flush=True)


class Refused(Exception):
    """The keyframe cannot be made, for a reason worth showing to the person waiting."""


def load_pipeline(lora: str, models: str, *, allow_small_gpu: bool = False, say=say):
    """Qwen-Image-2.1 with one LoRA applied, on the GPU. Takes a few minutes."""
    if not os.path.isfile(lora):
        raise Refused(f"No LoRA at {lora}")

    import torch

    if not torch.cuda.is_available():
        raise Refused("No NVIDIA GPU is usable from this Python environment.")
    gpu_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
    if gpu_gb < MIN_GPU_GB - 1 and not allow_small_gpu:
        raise Refused(
            f"This GPU has {gpu_gb:.0f} GB. The model needs at least {MIN_GPU_GB} GB "
            f"({torch.cuda.get_device_name(0)})."
        )

    from safetensors.torch import load_file

    local = os.path.join(models, REPO)
    if not os.path.exists(os.path.join(local, "DONE")):
        say("PHASE Downloading the base model (33 GB, first run only)")
        from huggingface_hub import snapshot_download

        snapshot_download(
            REPO,
            local_dir=local,
            allow_patterns=["transformer/*", "text_encoder/*", "vae/*", "processor/*"],
        )
        open(os.path.join(local, "DONE"), "w").close()
    os.environ["DIFFSYNTH_MODEL_BASE_PATH"] = models
    os.environ["DIFFSYNTH_SKIP_DOWNLOAD"] = "true"

    say("PHASE Loading the model")
    import diffsynth.pipelines.qwen_image_21 as qwen
    from diffsynth.pipelines.qwen_image import ModelConfig

    pipe = qwen.QwenImage21Pipeline.from_pretrained(
        torch_dtype=torch.bfloat16,
        device="cuda",
        model_configs=[
            ModelConfig(
                model_id=REPO,
                origin_file_pattern="transformer/diffusion_pytorch_model*.safetensors",
            ),
            ModelConfig(
                model_id=REPO, origin_file_pattern="text_encoder/model*.safetensors"
            ),
            ModelConfig(
                model_id=REPO,
                origin_file_pattern="vae/diffusion_pytorch_model*.safetensors",
            ),
        ],
        processor_config=ModelConfig(model_id=REPO, origin_file_pattern="processor/"),
    )
    pipe.load_lora(pipe.dit, state_dict=load_file(lora))
    return pipe


def generate(
    pipe, source: str, out: str, *, steps: int = 40, seed: int = 0, say=say
) -> str:
    """One Lumen frame in, the keyframe written to ``out``. Same inference as the eval."""
    if not os.path.isfile(source):
        raise Refused(f"No input image at {source}")

    from PIL import Image

    # The whole frame goes to the model, resized to its size (1920 x 1056). The model
    # team's own script cuts 12 rows off the top and the bottom instead; those rows then
    # have to be made up later, and the keyframe no longer lines up with the shot.
    original = Image.open(source).convert("RGB")
    lumen = original.resize((W, H), Image.LANCZOS)
    extra = {}
    if "progress_bar_cmd" in inspect.signature(pipe.__call__).parameters:
        # Report each denoising step, where this version of the pipeline allows it.
        def count(iterable, *_, **__):
            items = list(iterable)
            for index, item in enumerate(items, start=1):
                say("STEP", index, len(items))
                yield item

        extra["progress_bar_cmd"] = count

    say("PHASE Generating the keyframe")
    image = pipe(
        PROMPT,
        edit_image=lumen,
        height=H,
        width=W,
        seed=seed,
        num_inference_steps=steps,
        **extra,
    ).convert("RGB")
    # Back to the frame's own size, so the keyframe lines up with the shot pixel for pixel.
    image = image.resize(original.size, Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    image.save(out)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lora", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--models", default=os.path.expanduser("~/models"))
    parser.add_argument("--steps", type=int, default=40)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--allow-small-gpu",
        action="store_true",
        help=f"try anyway on a GPU with less than {MIN_GPU_GB} GB (not tested)",
    )
    args = parser.parse_args()
    try:
        if not os.path.isfile(args.input):
            raise Refused(f"No input image at {args.input}")
        pipe = load_pipeline(
            args.lora, args.models, allow_small_gpu=args.allow_small_gpu
        )
        generate(pipe, args.input, args.out, steps=args.steps, seed=args.seed)
    except Refused as error:
        print(error, file=sys.stderr, flush=True)
        raise SystemExit(2) from error
    say("DONE", args.out)


if __name__ == "__main__":
    main()
