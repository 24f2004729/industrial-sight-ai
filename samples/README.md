# IndustrialSight AI — Test Samples Specification

This directory contains synthesized industrial visual inspection benchmark images designed for reproducible unit, integration, and UI testing.

## Sample Inventory

| File | Category | Dimensions | Expected Quality Status | Expected Decision | Description |
|---|---|---|---|---|---|
| `sample_normal.png` | Normal | 640x480x3 | Valid (Laplacian > 100, Balanced exposure) | `PASS` | Machined metal cylindrical bearing with uniform brushed surface |
| `sample_defect.png` | Defect | 640x480x3 | Valid | `REJECT` | Severe surface gouge scratch and localized oxidation burn |
| `sample_borderline.png` | Borderline | 640x480x3 | Valid | `REVIEW` | Very faint hairline tool mark within intermediate tolerance band |
| `sample_corrupted.png` | Blurry / Defocused | 640x480x3 | Invalid (`FRAME_BLURRY`) | `REVIEW` | Severe optical defocus (Laplacian variance < 100) |
| `sample_overexposed.png` | Overexposed | 640x480x3 | Invalid (`FRAME_OVEREXPOSED`) | `REVIEW` | High-lux saturation exceeding maximum brightness threshold |

All samples are generated programmatically via `samples/generate_samples.py`.
