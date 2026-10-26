# IndustrialSight AI — Deployment & Environment Guide

---

## 1. Local Development Quickstart

### Prerequisites
- Python 3.11 to 3.14 (64-bit)
- PowerShell (Windows) or Bash (Linux)
- Git

### Installation
```powershell
# 1. Clone repository & change directory
cd "industrial sight ai"

# 2. Create and activate virtual environment (optional if using host python)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install pinned dependencies
python -m pip install -r requirements.txt

# 4. Initialize sample benchmark images & baseline weights
python samples/generate_samples.py
python scripts/train_baseline.py
```

### Running Applications
```powershell
# Start Streamlit Operator Dashboard
python -m streamlit run app/dashboard.py

# Start FastAPI REST API Service (on 127.0.0.1:8000)
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000

# Execute Full Automated Test Suite (46 Tests)
python -m pytest tests/ -v

# Run Quantitative Evaluation Benchmark
python evaluation/run.py
```

---

## 2. Docker / Containerization Guidelines
When deploying to containerized edge PCs (e.g. Advantech, Siemens IPC, NVIDIA Jetson):
- Bind mounts should be limited strictly to `data/` and `configs/`.
- Never run containers in privileged mode unless accessing `/dev/video*` USB camera device passthrough under Linux.
- Secrets must be passed via environment variables, not baked into container images.
