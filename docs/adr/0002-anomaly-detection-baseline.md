# ADR 0002: PyTorch Autoencoder Baseline for Visual Anomaly Detection

## Status
Accepted

## Context
Industrial inspection lines frequently suffer from extreme defect class imbalance: millions of normal parts are produced, but genuine defects are rare, varied, and unpredictable (scratches, pits, cracks, contamination). Supervised multi-class classification fails when unseen defect types occur.

## Decision
Implement an unsupervised Convolutional Autoencoder baseline trained on nominal non-defective components. Anomaly scores are computed from spatial reconstruction residual maps, complemented by a fast Classical CV edge variance baseline for comparison.

## Consequences
- Requires only normal parts for baseline training.
- Generates 2D spatial error heatmaps for defect localization.
- Requires dual-threshold calibration to absorb normal manufacturing variations.
