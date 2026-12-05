"""PyTorch: report the device (cuda/cpu) and run a tiny forward pass on it."""

import shutil

import torch
from torch import nn


def test_device_and_forward_pass(detail):
    has_nvidia = shutil.which("nvidia-smi") is not None
    if has_nvidia:
        assert torch.cuda.is_available(), "NVIDIA GPU present but torch can't use CUDA"
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    model = nn.Sequential(nn.Linear(16, 32), nn.ReLU(), nn.Linear(32, 4)).to(device)
    x = torch.randn(8, 16, device=device)
    with torch.no_grad():
        y = model(x)

    assert y.shape == (8, 4)
    assert y.device.type == device.type
    name = torch.cuda.get_device_name(0) if device.type == "cuda" else "CPU"
    detail(f"torch {torch.__version__} on {device.type} ({name}), output {tuple(y.shape)}")
