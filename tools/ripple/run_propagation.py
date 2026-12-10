#!/usr/bin/env python3
"""Keyframe propagation with LTX Ripple: one keyframe in, its look carried over the shot.

    python run_propagation.py --video <Lumen video> --keyframe <keyframe image> --out <new.mov>
        [--keyframe-frame 0] [--models ~/models] [--lora <LTX25_Ripple_v11.safetensors>]
        [--width 1280 --height 704] [--strength 1.35] [--seed 0]

The model is LTX-2.5 (Lightricks) with the LTX Ripple IC-LoRA (WepeNerd), run the way the
LoRA's own demo runs it (https://huggingface.co/spaces/WepeNerd/ltx-ripple-demo): the
edited frame is put in front of the original frames as the guide, 8 distilled steps, no CFG.

What this script adds for a shot that must line up with its plate:

  * Every frame of the video is kept, at its own frame rate. The demo resamples to 24 fps
    and caps the length.
  * The output has the same number of frames as the input and frame i of the output is
    frame i of the input. The model's own output starts with the keyframe and is one frame
    late, so that first frame is dropped (``--shift``).
  * The keyframe may be any frame. Ripple works from the first frame, so for a keyframe at
    frame k the shot is run in two parts: k to the end, and k back to the start.
  * The whole picture goes to the model, resized to its size (1280 x 704), and comes back
    resized to the video's size. Nothing is cropped and nothing is padded.
  * Nothing of the original picture is copied into the result: the model's 1280 x 704
    picture is resized to the delivery size, and that is all.
  * ``--upsample`` is an experiment, off by default: LTX's own latent upsampler doubles the
    output to 2560 x 1408 before it is decoded. Used alone, without the second denoising
    pass LTX pairs it with, it gave a smeared, painted look on the POC shots.

It prints ``PHASE <text>``, ``STEP <i> <n>`` and at the end ``DONE <path>``.
"""

from __future__ import annotations

import argparse
import inspect
import math
import os
import subprocess
import sys
import time
from pathlib import Path

BASE_MODEL = "Lightricks/LTX-2.5-Diffusers"
LORA_REPO = "WepeNerd/LTX-Ripple"
LORA_FILE = "LTX25_Ripple_v11.safetensors"
PROMPT = (
    "Use the reference video for motion, timing, camera movement, composition, "
    "and unchanged scene content, while consistently propagating the visual edit "
    "established in the first frame throughout the video."
)
NEGATIVE = (
    "blurry, low resolution, ugly, garbled mess, compression artifacts, glitch, "
    "stop motion, still image, pixelated, robotic voice, oversaturated"
)
# The parts of the base model the pipeline loads. The rest (about 100 GB) is not fetched.
BASE_FILES = [
    "model_index.json",
    "transformer/config.json",
    "transformer/diffusion_pytorch_model-0000*-of-00004.safetensors",
    "transformer/diffusion_pytorch_model.safetensors.index.json",
    "vae/config.json",
    "vae/diffusion_pytorch_model.safetensors",
    "text_encoder/config.json",
    "text_encoder/model-*.safetensors",
    "text_encoder/model.safetensors.index.json",
    "text_encoder/generation_config.json",
    "tokenizer/tokenizer.json",
    "tokenizer/tokenizer_config.json",
    "tokenizer/chat_template.jinja",
    "connectors/config.json",
    "connectors/diffusion_pytorch_model-0000*-of-00002.safetensors",
    "connectors/diffusion_pytorch_model.safetensors.index.json",
    "scheduler/scheduler_config.json",
    "processor/processor_config.json",
    "processor/chat_template.jinja",
    "processor/tokenizer.json",
    "processor/tokenizer_config.json",
    "audio_vae/config.json",
    "audio_vae/diffusion_pytorch_model.safetensors",
    "vocoder/config.json",
    "vocoder/diffusion_pytorch_model.safetensors",
]


class Refused(Exception):
    """The run cannot start, and the message says why in plain words."""


def say(*parts: object) -> None:
    print(*parts, flush=True)


# ------------------------------------------------------------------------ the model


def base_model_dir(models: str) -> str:
    """Where the base model is on disk; it is fetched there on first use."""
    target = os.path.join(models, BASE_MODEL)
    if os.path.isfile(os.path.join(target, "model_index.json")) and os.path.isdir(
        os.path.join(target, "transformer")
    ):
        return target
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import GatedRepoError

    say("PHASE Downloading the base model (about 70 GB, first time only)")
    try:
        snapshot_download(BASE_MODEL, local_dir=target, allow_patterns=BASE_FILES)
    except GatedRepoError as error:
        raise Refused(
            f"{BASE_MODEL} is gated on Hugging Face. Accept its terms on "
            f"https://huggingface.co/{BASE_MODEL} with your account, then log in on this "
            "machine with `hf auth login`."
        ) from error
    return target


def load_pipeline(
    models: str, lora: str, *, offload: bool = False, strength: float = 1.35, say=say
):
    """Load LTX-2.5 with the Ripple LoRA at ``strength``. ``lora`` is the LoRA file on disk.

    The model is kept on the GPU, which is what makes a shot take about 80 s on an A100
    80 GB. The prompt never changes, so it is encoded once here and the text encoder (24 GB)
    is then taken off the GPU: that leaves room for longer shots and for run after run.
    ``offload`` is the slow, small-memory way: each part visits the GPU only while it works.

    The strength is set here, once. Setting it again after the model has run fails: by
    then its weights have been moved to the GPU inside a no-gradient block.
    """
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    import torch
    from diffusers import LTX2InContextPipeline

    if not torch.cuda.is_available():
        raise Refused("No NVIDIA GPU is available to this Python environment.")
    if not os.path.isfile(lora):
        raise Refused(f"There is no LoRA file at {lora}.")
    base = base_model_dir(models)
    say("PHASE Loading the propagation model")
    pipe = LTX2InContextPipeline.from_pretrained(
        base, torch_dtype=torch.bfloat16, prompt_enhancer=None
    )
    pipe.load_lora_weights(
        os.path.dirname(lora), weight_name=os.path.basename(lora), adapter_name="ripple"
    )
    pipe.set_adapters("ripple", adapter_weights=float(strength))
    pipe.ripple_prompts = {}
    if offload:
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
        encoded_prompt(pipe, PROMPT)
        pipe.text_encoder.to("cpu")
        torch.cuda.empty_cache()
    pipe.ripple_offload = offload
    pipe.ripple_models = models
    pipe.ripple_upsampler = None  # loaded the first time it is asked for
    pipe.vae.enable_tiling()
    return pipe


def latent_upsampler(pipe, models: str):
    """LTX's own 2x upsampler, which works on the model's latents before they are decoded."""
    import torch
    from diffusers import LTX2LatentUpsamplePipeline
    from diffusers.models.latent_upscaler import LTX2LatentUpsamplerModel

    folder = os.path.join(models, BASE_MODEL)
    if not os.path.isdir(os.path.join(folder, "latent_upsampler")):
        from huggingface_hub import snapshot_download

        snapshot_download(
            BASE_MODEL, local_dir=folder, allow_patterns=["latent_upsampler/*"]
        )
    model = LTX2LatentUpsamplerModel.from_pretrained(
        folder, subfolder="latent_upsampler", torch_dtype=torch.bfloat16
    )
    upsample = LTX2LatentUpsamplePipeline(vae=pipe.vae, latent_upsampler=model)
    upsample.latent_upsampler.to("cuda")
    return upsample


def encoded_prompt(pipe, prompt: str) -> dict[str, object]:
    """The prompt as the model takes it, encoded once and kept."""
    import torch

    if prompt not in pipe.ripple_prompts:
        encoder = pipe.text_encoder
        back = next(encoder.parameters()).device.type != "cuda"
        if back:  # another prompt than the usual one: the encoder visits the GPU again
            encoder.to("cuda")
        with torch.no_grad():
            embeds, mask, negative, negative_mask = pipe.encode_prompt(
                prompt, NEGATIVE, do_classifier_free_guidance=True, device="cuda"
            )
        if back:
            encoder.to("cpu")
            torch.cuda.empty_cache()
        pipe.ripple_prompts[prompt] = {
            "prompt_embeds": embeds,
            "prompt_attention_mask": mask,
            "negative_prompt_embeds": negative,
            "negative_prompt_attention_mask": negative_mask,
        }
    return pipe.ripple_prompts[prompt]


# ------------------------------------------------------------------------ pictures


def fit(image, width: int, height: int):
    """The whole picture at the model's size. Nothing is cut off and nothing is padded:
    a 1920 x 1080 frame at 1280 x 704 is 2 % flatter, and ``restore`` undoes exactly that."""
    from PIL import Image

    return image.convert("RGB").resize((width, height), Image.LANCZOS)


def restore(frames, width: int, height: int):
    """The model's frames at the delivery size: a plain resize, done on the GPU a few frames
    at a time. Nothing is added to the picture and nothing is taken from the original.
    Yields one PIL image per frame."""
    import numpy as np
    import torch
    import torch.nn.functional as F
    from PIL import Image

    for start in range(0, len(frames), 8):
        stack = np.stack(
            [np.asarray(image.convert("RGB")) for image in frames[start : start + 8]]
        )
        pictures = torch.from_numpy(stack).to("cuda").permute(0, 3, 1, 2).float()
        if pictures.shape[-2:] != (height, width):
            smaller = height < pictures.shape[-2]
            pictures = F.interpolate(
                pictures,
                size=(height, width),
                mode="bicubic",
                antialias=smaller,
                align_corners=False,
            )
        done = pictures.clamp(0, 255).round().byte().permute(0, 2, 3, 1).cpu().numpy()
        for picture in done:
            yield Image.fromarray(picture)


def read_video(path: str):
    """Every frame of the video as PIL images, and its frame rate."""
    import imageio
    from PIL import Image

    reader = imageio.get_reader(path)
    try:
        fps = float(reader.get_meta_data().get("fps") or 0) or 25.0
        frames = [Image.fromarray(frame) for frame in reader]
    finally:
        reader.close()
    if len(frames) < 2:
        raise Refused(f"{path} has fewer than two frames.")
    return frames, fps


def write_prores(
    frames, path: str, fps: float, profile: int = 3, tagged: bool = True
) -> None:
    """Write PIL frames as ProRes 422, 10-bit. Profile 3 is HQ.

    The pixels are Rec.709 either way. ``tagged`` says whether the file also carries the
    Rec.709 tags; a shot whose plate has none gets a new video with none.
    """
    frames = iter(frames)
    first = next(frames)
    width, height = first.size
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tags = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    convert = "scale=in_range=full:out_range=tv:out_color_matrix=bt709"
    if tagged:
        # ffmpeg 7 takes the colour tags from the frames, not only from the options below,
        # so the frames carry them too. (ffmpeg 6 needed only the options.)
        convert += (
            ",setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
        )
    command = [
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", f"{fps:g}", "-i", "-",
        "-vf", convert,
        "-c:v", "prores_ks", "-profile:v", str(profile), "-pix_fmt", "yuv422p10le",
        *(tags if tagged else []), "-color_range", "tv", "-r", f"{fps:g}", path,
    ]  # fmt: skip
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdin is not None
    process.stdin.write(first.convert("RGB").tobytes())
    for frame in frames:
        process.stdin.write(frame.convert("RGB").tobytes())
    process.stdin.close()
    errors = process.stderr.read().decode(errors="replace") if process.stderr else ""
    if process.wait() != 0:
        raise Refused(f"The output video could not be written: {errors.strip()[-300:]}")


# ------------------------------------------------------------------------ the run


def frames_for(count: int) -> int:
    """The model's next valid length (8k + 1) that holds ``count`` frames."""
    return max(9, math.ceil((count - 1) / 8) * 8 + 1)


def ripple(
    pipe, keyframe, frames, *, fps, seed, prompt, shift, on_step, upsample=False
):
    """Carry ``keyframe``'s look over ``frames``; ``frames[0]`` is the frame it shows.

    Returns one new picture per frame given, in the same order.
    """
    import numpy as np
    import torch
    from diffusers.pipelines.ltx2.pipeline_ltx2_ic_lora import LTX2ReferenceCondition
    from diffusers.pipelines.ltx2.utils import DISTILLED_SIGMA_VALUES
    from PIL import Image

    width, height = keyframe.size
    length = frames_for(len(frames) + shift)
    # The guide: the keyframe, then the original frames. Short of a valid length, the
    # last frame is held.
    guide = [keyframe, *frames]
    guide += [guide[-1]] * (length - len(guide))
    extra = {}
    if (
        on_step
        and "callback_on_step_end" in inspect.signature(pipe.__call__).parameters
    ):
        total = len(DISTILLED_SIGMA_VALUES)

        def step_done(_pipe, step, _timestep, kwargs):
            on_step(step + 1, total)
            return kwargs

        extra["callback_on_step_end"] = step_done
    words = (
        {"prompt": prompt, "negative_prompt": NEGATIVE}
        if pipe.ripple_offload
        else encoded_prompt(pipe, prompt)
    )
    with torch.no_grad():
        output = pipe(
            **words,
            reference_conditions=[
                LTX2ReferenceCondition(frames=guide[:length], strength=1.0)
            ],
            height=height,
            width=width,
            num_frames=length,
            frame_rate=fps,
            sigmas=DISTILLED_SIGMA_VALUES,
            guidance_scale=1.0,
            stg_scale=0.0,
            modality_scale=1.0,
            audio_guidance_scale=1.0,
            audio_stg_scale=0.0,
            audio_modality_scale=1.0,
            generator=torch.Generator("cuda").manual_seed(seed),
            output_type="latent" if upsample else "np",
            return_dict=False,
            **extra,
        )
        if upsample:
            # Doubled in the model's own latent space, then decoded: 2560 x 1408 pictures.
            if pipe.ripple_upsampler is None:
                pipe.ripple_upsampler = latent_upsampler(pipe, pipe.ripple_models)
            output = pipe.ripple_upsampler(
                latents=output[0],
                latents_normalized=False,  # the pipeline hands its latents back denormalised
                height=height,
                width=width,
                num_frames=length,
                output_type="np",
                return_dict=False,
            )
    video = (np.clip(output[0][0], 0.0, 1.0) * 255).round().astype(np.uint8)
    made = [Image.fromarray(frame) for frame in video]
    del output
    torch.cuda.empty_cache()  # so the next shot starts with the GPU's memory in one piece
    return made[shift : shift + len(frames)]


def propagate(
    pipe,
    video: str,
    keyframe: str,
    out: str,
    *,
    keyframe_frame: int = 0,
    width: int = 1280,
    height: int = 704,
    seed: int = 0,
    prompt: str = PROMPT,
    shift: int = 1,
    out_size: tuple[int, int] | None = None,
    tagged: bool = True,
    upsample: bool = False,
    say=say,
) -> dict[str, object]:
    """Make the new background video for one shot. Returns what was made and how long."""
    from PIL import Image

    if width % 32 or height % 32:
        raise Refused("The model's width and height must be multiples of 32.")
    say("PHASE Reading the original background video")
    originals, fps = read_video(video)
    count = len(originals)
    if not 0 <= keyframe_frame < count:
        raise Refused(
            f"Keyframe frame {keyframe_frame} is outside the video (0 to {count - 1})."
        )
    source_size = originals[0].size
    frames = [fit(frame, width, height) for frame in originals]
    key = fit(Image.open(keyframe), width, height)

    # Ripple works from the first frame: forward from the keyframe, and back from it.
    parts = [("forward", frames[keyframe_frame:])]
    if keyframe_frame > 0:
        parts.append(("back", frames[keyframe_frame::-1]))
    result: list = [None] * count
    started = time.monotonic()
    step_ends: list[float] = []  # when each denoising step ended, to split the time up
    for index, (direction, part) in enumerate(parts):
        label = f"part {index + 1} of {len(parts)}" if len(parts) > 1 else "the shot"
        say(f"PHASE Propagating the keyframe over {label} ({len(part)} frames)")

        def on_step(step: int, total: int, index: int = index) -> None:
            step_ends.append(time.monotonic())
            say("STEP", index * total + step, len(parts) * total)

        made = ripple(
            pipe, key, part, fps=fps, seed=seed, prompt=prompt, shift=shift, on_step=on_step,
            upsample=upsample,
        )  # fmt: skip
        for offset, picture in enumerate(made):
            at = (
                keyframe_frame + offset
                if direction == "forward"
                else keyframe_frame - offset
            )
            # The keyframe's own frame comes from the forward part.
            if result[at] is None:
                result[at] = picture
    ended = time.monotonic()
    seconds = round(ended - started, 1)
    # Where the time went, for a one-part shot: before the first step (the pictures are
    # prepared and encoded), the steps themselves, and after the last (decoding).
    phases = {}
    if len(parts) == 1 and len(step_ends) > 1:
        one_step = (step_ends[-1] - step_ends[0]) / (len(step_ends) - 1)
        phases = {
            "prepare_seconds": round(step_ends[0] - one_step - started, 1),
            "denoise_seconds": round(one_step * len(step_ends), 1),
            "decode_seconds": round(ended - step_ends[-1], 1),
        }

    say("PHASE Writing the new background video")
    writing = time.monotonic()
    target = out_size or source_size
    write_prores(restore(result, *target), out, fps, tagged=tagged)
    say("DONE", out)
    return {
        "path": out,
        "frame_count": count,
        "fps": fps,
        "width": target[0],
        "height": target[1],
        "seconds": seconds,
        **phases,
        "write_seconds": round(time.monotonic() - writing, 1),
        "model_size": f"{width}x{height}",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--video", required=True, help="the original background (Lumen) video"
    )
    parser.add_argument("--keyframe", required=True, help="the keyframe image")
    parser.add_argument("--out", required=True, help="the new background video (.mov)")
    parser.add_argument("--keyframe-frame", type=int, default=0, help="counted from 0")
    parser.add_argument("--models", default=os.path.expanduser("~/models"))
    parser.add_argument(
        "--lora", default="", help=f"default: <models>/{LORA_REPO}/{LORA_FILE}"
    )
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=704)
    parser.add_argument("--strength", type=float, default=1.35)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--prompt", default=PROMPT)
    parser.add_argument(
        "--shift", type=int, default=1, help="frames the model's output is late"
    )
    parser.add_argument(
        "--offload", action="store_true", help="small GPU: slower, less memory"
    )
    parser.add_argument(
        "--upsample",
        action="store_true",
        help="double the output with the model's upsampler",
    )
    args = parser.parse_args()
    lora = args.lora or os.path.join(args.models, LORA_REPO, LORA_FILE)
    try:
        pipe = load_pipeline(
            args.models, lora, offload=args.offload, strength=args.strength
        )
        made = propagate(
            pipe, args.video, args.keyframe, args.out,
            keyframe_frame=args.keyframe_frame, width=args.width, height=args.height,
            seed=args.seed, prompt=args.prompt, shift=args.shift, upsample=args.upsample,
        )  # fmt: skip
    except Refused as refusal:
        print(f"ERROR {refusal}", file=sys.stderr, flush=True)
        return 2
    say("SECONDS", made["seconds"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
