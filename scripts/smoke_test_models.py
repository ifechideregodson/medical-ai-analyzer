"""Download pinned research artifacts and run a CPU-only inference smoke test.

Artifacts are loaded only after their SHA256 hashes match the reviewed release
metadata. These checks prove packaging/runtime compatibility, not clinical validity.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

import torch
from PIL import Image
from torchvision import transforms

ARTIFACTS = {
    "xray": {
        "model": "https://github.com/ifechideregodson/medical-ai-analyzer/releases/download/model-v2/model.pth",
        "labels": "https://github.com/ifechideregodson/medical-ai-analyzer/releases/download/model-v2/labels.json",
        "sha256": "2f4c05397fded65ec5ca788be9c7dd8535f0822c419fee896612619f021e918f",
    },
    "skin": {
        "model": "https://github.com/ifechideregodson/medical-ai-analyzer/releases/download/model-v3/model.pth",
        "labels": "https://github.com/ifechideregodson/medical-ai-analyzer/releases/download/model-v3/labels.json",
        "sha256": "5a9fea25858bc119939d3509e06114d810a0181e776d5e47ad18e5114e1efcf2",
    },
}


def download(url: str, destination: Path) -> None:
    request = Request(url, headers={"User-Agent": "medical-ai-analyzer-ci/1.0"})
    with urlopen(request, timeout=300) as response, destination.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            output.write(chunk)


def main() -> None:
    torch.set_num_threads(1)
    root = Path(os.environ.get("MODEL_SMOKE_DIR", "/tmp/medai-model-smoke"))
    root.mkdir(parents=True, exist_ok=True)
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    image = transform(Image.new("RGB", (224, 224), "white")).unsqueeze(0)

    for kind, metadata in ARTIFACTS.items():
        model_path = root / f"{kind}.pth"
        labels_path = root / f"{kind}-labels.json"
        download(metadata["model"], model_path)
        digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
        if digest != metadata["sha256"]:
            raise RuntimeError(f"{kind}: SHA256 mismatch: {digest}")
        download(metadata["labels"], labels_path)
        labels = json.loads(labels_path.read_text(encoding="utf-8"))
        if not isinstance(labels, list) or len(labels) < 2:
            raise RuntimeError(f"{kind}: invalid labels metadata")

        # Full nn.Module artifacts are trusted only because the exact release
        # bytes were pinned above. Keep weights_only=False explicit for PyTorch 2.4.
        model = torch.load(model_path, map_location="cpu", weights_only=False)
        if not isinstance(model, torch.nn.Module):
            raise TypeError(f"{kind}: artifact is not a serialized torch.nn.Module")
        model.eval()
        with torch.inference_mode():
            logits = model(image)
        if not isinstance(logits, torch.Tensor) or logits.ndim != 2 or logits.shape[0] != 1:
            raise RuntimeError(f"{kind}: invalid model output shape")
        if logits.shape[1] != len(labels):
            raise RuntimeError(
                f"{kind}: model outputs {logits.shape[1]} classes but labels contain {len(labels)}"
            )
        if not torch.isfinite(logits).all():
            raise RuntimeError(f"{kind}: model output contains non-finite values")
        print(f"{kind}: checksum OK; CPU forward pass OK; classes={len(labels)}; shape={tuple(logits.shape)}")


if __name__ == "__main__":
    main()
