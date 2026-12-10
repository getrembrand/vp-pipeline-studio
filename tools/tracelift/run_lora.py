# Lumen -> path-traced with one of the per-scene Qwen-Image-2.1 LoRAs (Task 5b). Needs one GPU with >= 48 GB (A100 80 GB tested).
# Same inference as our eval (t5_eval.py): 1920x1056 centre crop of the input, fixed prompt, 40 steps, seed 0, CFG 1.
# Usage: python run_lora.py --lora loras/AxelHouse_20261123_step3000.safetensors --input <images and/or folders> --out <folder>
#        [--models <dir holding Qwen/Qwen-Image-2.1>]  (downloaded from Hugging Face on first use if missing)
import argparse, glob, os
import torch
import torchvision.transforms.functional as TF
from PIL import Image
from safetensors.torch import load_file

ap = argparse.ArgumentParser()
ap.add_argument("--lora", required=True); ap.add_argument("--input", required=True, nargs="+"); ap.add_argument("--out", required=True)
ap.add_argument("--models", default=os.path.expanduser("~/models")); ap.add_argument("--steps", type=int, default=40)
ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args()
H, W = 1056, 1920
PROMPT = ("Re-render this image with physically accurate path-traced lighting. "   # the prompt used in training
          "Keep the scene, geometry, materials and camera exactly the same.")

R = "Qwen/Qwen-Image-2.1"; Q = os.path.join(a.models, R)
if not os.path.exists(os.path.join(Q, "DONE")):
    from huggingface_hub import snapshot_download
    snapshot_download(R, local_dir=Q, allow_patterns=["transformer/*", "text_encoder/*", "vae/*", "processor/*"])
    open(os.path.join(Q, "DONE"), "w").close()
os.environ["DIFFSYNTH_MODEL_BASE_PATH"] = a.models; os.environ["DIFFSYNTH_SKIP_DOWNLOAD"] = "true"
from diffsynth.pipelines.qwen_image import ModelConfig
import diffsynth.pipelines.qwen_image_21 as P

pipe = P.QwenImage21Pipeline.from_pretrained(torch_dtype=torch.bfloat16, device="cuda", model_configs=[
    ModelConfig(model_id=R, origin_file_pattern="transformer/diffusion_pytorch_model*.safetensors"),
    ModelConfig(model_id=R, origin_file_pattern="text_encoder/model*.safetensors"),
    ModelConfig(model_id=R, origin_file_pattern="vae/diffusion_pytorch_model*.safetensors")],
    processor_config=ModelConfig(model_id=R, origin_file_pattern="processor/"))
pipe.load_lora(pipe.dit, state_dict=load_file(a.lora))

files = [f for i in a.input for f in (sorted(glob.glob(os.path.join(i, "*.png"))) if os.path.isdir(i) else [i])]
os.makedirs(a.out, exist_ok=True)
for f in files:
    lum = TF.center_crop(Image.open(f).convert("RGB"), (H, W))   # 1920x1080 renders lose 12 px top and bottom
    out = pipe(PROMPT, edit_image=lum, height=H, width=W, seed=a.seed, num_inference_steps=a.steps).convert("RGB")
    out.save(os.path.join(a.out, os.path.basename(f))); print(f, "->", os.path.join(a.out, os.path.basename(f)), flush=True)
