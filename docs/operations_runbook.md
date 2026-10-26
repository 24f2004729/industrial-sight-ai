# IndustrialSight AI — Operations & Diagnostics Runbook

---

## 1. Diagnostics Checklist

| Symptom | Probable Cause | Action |
|---|---|---|
| **Camera frame returns `FRAME_INVALID`** | USB cable disconnected or camera index occupied | Verify index with `cv2.VideoCapture(0)`. Confirm device access permissions in Windows Camera Privacy Settings. |
| **All parts returning `REVIEW` (`FRAME_BLURRY`)** | Lens out of focus, dust on optic, or low aperture | Adjust manual focus ring until Laplacian variance > 100.0. Clean optical surface. |
| **Controller in `FAULT` State** | Software stop activated or interlock triggered | Check Dashboard Tab 4 (Safety Console). Verify physical guard switch, then click **RESET FAULTS & RESTORE READY**. |
| **Database Lock / Busy** | Multiple concurrent writers accessing SQLite | Check for unclosed connections. For high concurrency, migrate `SQLITE_PATH` to PostgreSQL. |
| **Model Incompatible / Checksum Mismatch** | Corrupt weights file | Re-run `python scripts/train_baseline.py` to regenerate baseline checkpoint. |

---

## 2. Emergency Recovery Protocol
1. Press hard-wired mechanical E-Stop if any unexpected physical motion occurs.
2. In dashboard, click **ACTIVATE SOFTWARE STOP**.
3. Inspect `data/industrial_sight.db` and console structured logs for correlation ID and reason code.
