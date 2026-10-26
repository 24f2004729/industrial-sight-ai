"""Generate realistic synthetic industrial inspection samples for reproducible local testing."""

from pathlib import Path
import cv2
import numpy as np


def generate_industrial_samples(output_dir: str = "samples"):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # 1. Normal Sample (Uniform machined brushed metal texture with centered component)
    img_normal = np.full((480, 640, 3), 180, dtype=np.uint8)
    # Add subtle brushed metal horizontal grain
    noise = np.random.normal(0, 8, (480, 640)).astype(np.int16)
    for c in range(3):
        channel = img_normal[:, :, c].astype(np.int16) + noise
        img_normal[:, :, c] = np.clip(channel, 0, 255).astype(np.uint8)
    
    # Draw centered precision industrial bearing/component
    cv2.circle(img_normal, (320, 240), 120, (140, 140, 140), -1)
    cv2.circle(img_normal, (320, 240), 118, (210, 210, 210), 2)
    cv2.circle(img_normal, (320, 240), 60, (90, 90, 90), -1)
    cv2.circle(img_normal, (320, 240), 58, (160, 160, 160), 2)
    cv2.imwrite(str(out / "sample_normal.png"), img_normal)

    # 2. Defect Sample (Prominent dark fracture scratch, surface gouge, and burn mark)
    img_defect = img_normal.copy()
    # Gouge/scratch across the component face
    pts = np.array([[260, 200], [285, 230], [330, 250], [370, 290]], np.int32)
    cv2.polylines(img_defect, [pts], isClosed=False, color=(20, 20, 20), thickness=4)
    # Burn / oxidation spot
    cv2.circle(img_defect, (310, 235), 18, (30, 50, 60), -1)
    cv2.imwrite(str(out / "sample_defect.png"), img_defect)

    # 3. Borderline Sample (Moderate tooling chatter mark in intermediate tolerance band)
    img_borderline = img_normal.copy()
    cv2.line(img_borderline, (260, 200), (360, 300), (45, 45, 45), 2)
    cv2.line(img_borderline, (275, 205), (375, 305), (75, 75, 75), 2)
    cv2.line(img_borderline, (250, 195), (350, 295), (60, 60, 60), 2)
    cv2.imwrite(str(out / "sample_borderline.png"), img_borderline)

    # 4. Corrupted / Blurry Sample (Heavy Gaussian blur to trigger blur quality rejection)
    img_blurry = cv2.GaussianBlur(img_normal, (45, 45), 0)
    cv2.imwrite(str(out / "sample_corrupted.png"), img_blurry)

    # 5. Overexposed Sample
    img_overexposed = np.full((480, 640, 3), 250, dtype=np.uint8)
    cv2.imwrite(str(out / "sample_overexposed.png"), img_overexposed)

    print(f"Generated 5 sample images in {out.resolve()}")


if __name__ == "__main__":
    generate_industrial_samples()
