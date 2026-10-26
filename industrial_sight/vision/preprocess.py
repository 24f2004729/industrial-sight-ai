"""Image preprocessing and normalization for industrial defect inference."""

import time
from typing import Tuple, Dict, Any
import cv2
import numpy as np
import torch


def preprocess_image(
    image: np.ndarray,
    target_width: int = 256,
    target_height: int = 256,
    normalize_imagenet: bool = True,
) -> Tuple[torch.Tensor, float]:
    """
    Standardize raw BGR image array into model-ready PyTorch Tensor.
    
    Returns:
        tensor: Shape (1, 3, target_height, target_width)
        elapsed_ms: Preprocessing execution time in milliseconds
    """
    t0 = time.perf_counter()

    if image is None or not isinstance(image, np.ndarray):
        raise ValueError("Cannot preprocess null or non-numpy image.")

    # 1. Color space conversion: OpenCV BGR -> PyTorch RGB
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    # 2. Geometry resizing with bilinear interpolation
    resized = cv2.resize(rgb, (target_width, target_height), interpolation=cv2.INTER_LINEAR)

    # 3. Convert HWC uint8 [0, 255] to CHW float32 [0.0, 1.0]
    tensor = torch.from_numpy(resized.astype(np.float32) / 255.0).permute(2, 0, 1).unsqueeze(0)

    # 4. Optional ImageNet standardization
    if normalize_imagenet:
        mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        tensor = (tensor - mean) / std

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return tensor, round(elapsed_ms, 3)
