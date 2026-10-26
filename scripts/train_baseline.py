"""Fit the baseline Convolutional Autoencoder on normal industrial component patterns."""

import sys
import time
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

from industrial_sight.vision.model_loader import ConvAutoencoder
from industrial_sight.vision.preprocess import preprocess_image


def train_baseline_autoencoder(
    normal_image_path: str = "samples/sample_normal.png",
    model_save_path: str = "models/baseline_autoencoder.pt",
    epochs: int = 40,
    device: str = "cpu"
):
    print(f"Training baseline autoencoder on {normal_image_path}...")
    img = cv2.imread(normal_image_path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Could not load {normal_image_path}")

    # Generate synthetic variations of the normal component (flips, slight lighting shifts)
    augmented = []
    base_tensor, _ = preprocess_image(img, normalize_imagenet=False)
    augmented.append(base_tensor)

    for alpha in [0.95, 1.0, 1.05]:
        for beta in [-5, 0, 5]:
            shifted = np.clip(alpha * img.astype(np.float32) + beta, 0, 255).astype(np.uint8)
            t, _ = preprocess_image(shifted, normalize_imagenet=False)
            augmented.append(t)
            # Horizontal flip
            flipped = cv2.flip(shifted, 1)
            tf, _ = preprocess_image(flipped, normalize_imagenet=False)
            augmented.append(tf)

    batch = torch.cat(augmented, dim=0).to(device)  # (N, 3, 256, 256)
    print(f"Prepared training batch of {len(batch)} normal augmented samples.")

    model = ConvAutoencoder().to(device)
    optimizer = optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-5)
    criterion = nn.MSELoss()

    model.train()
    t0 = time.time()
    for ep in range(epochs):
        optimizer.zero_grad()
        out = model(batch)
        loss = criterion(out, batch)
        loss.backward()
        optimizer.step()
        if (ep + 1) % 10 == 0:
            print(f"Epoch [{ep+1}/{epochs}] Loss: {loss.item():.6f}")

    print(f"Training completed in {time.time() - t0:.2f}s. Final loss: {loss.item():.6f}")
    save_path = Path(model_save_path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), save_path)
    print(f"Saved verified model checkpoint to {save_path.resolve()}")


if __name__ == "__main__":
    train_baseline_autoencoder()
