# IndustrialSight AI — Known Limitations & Risk Analysis

**Standard Reference:** Section 18 of Implementation Specification  
**Status:** Documented and Transparent

---

## 1. Domain Shift & Illumination Sensitivity
- **Synthetic vs. Factory Reality:** The baseline autoencoder was trained on standardized reference images with controlled brushed metal textures. In an uncalibrated factory floor, variable ambient lighting, lens flare, dust, and vibrations will introduce reconstruction noise, pushing normal parts into the REVIEW band.
- **Mitigation:** Integrate telecentric industrial lenses, ring diffuse lighting, and domain adaptation fine-tuning on factory-specific lots.

## 2. Timing & Conveyor Synchronization
- **Absence of Hardware Encoder Trigger:** In high-speed conveyor lines, visual capture must be triggered by physical optical break-beams or rotary shaft encoders. The prototype currently simulates item arrival. Real high-speed sorting requires hardware-synchronized triggers to prevent frame-to-item displacement.

## 3. Physical Robot & Controller Scope
- **Closed-Loop Simulator:** The sorting controller is a verified, deterministic Python state machine simulator. It does not certify physical pneumatic piston speeds, friction, or fieldbus jitter.
- **Actuation Disabled:** Physical actuation remains disabled (`physical_actuation_enabled: false`) until device-specific safety reviews are completed.

## 4. Operating System & Real-Time Determinism
- **Python GIL & Windows Scheduler:** Standard Python running on Windows 11 does not guarantee hard real-time determinism (sub-millisecond jitter bounds). Safety-critical stop interlocks must remain in dedicated safety PLCs (SIL 2/3, PL d/e) rather than software application layers.
