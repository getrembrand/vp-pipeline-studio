#!/bin/bash
# Python env for run_lora.py: Python 3.12 venv in ./env with the exact versions we trained and evaluated with.
# Needs an NVIDIA driver for CUDA 13.0 wheels. Usage: bash setup.sh && source env/bin/activate
set -euo pipefail
python3.12 -m venv env && source env/bin/activate
pip install torch==2.13.0 torchvision==0.28.0 --index-url https://download.pytorch.org/whl/cu130
[ -d DiffSynth-Studio ] || git clone https://github.com/modelscope/DiffSynth-Studio.git
git -C DiffSynth-Studio checkout -q f690e468dcb7d4ca213581c5c6cb70a6b07847d0   # DiffSynth-Studio main, 2026-11-27
pip install -e DiffSynth-Studio
pip install huggingface_hub hf_transfer
python -c "import torch, diffsynth; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"
