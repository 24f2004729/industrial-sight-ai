"""IndustrialSight AI — Streamlit Operator Dashboard."""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import time
import cv2
import numpy as np
import streamlit as st
from PIL import Image

from industrial_sight.config import load_config
from industrial_sight.service import InspectionService
from industrial_sight.schemas import DecisionEnum, ActionVerificationStatus

# Page configuration
st.set_page_config(
    page_title="IndustrialSight AI | Industrial CV & Sorting",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize service in Streamlit session state
@st.cache_resource
def get_service():
    cfg = load_config()
    return InspectionService(config=cfg)

service = get_service()

# Initialize session ID in state
if "session_id" not in st.session_state:
    st.session_state.session_id = service.start_session(mode=service.config.app.mode, source="dashboard")
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "is_stopped" not in st.session_state:
    st.session_state.is_stopped = False


# Sidebar
st.sidebar.title("IndustrialSight AI")
st.sidebar.caption("Closed-Loop Industrial Visual Inspection & Sorting")

st.sidebar.markdown("### Operational Controls")
mode = st.sidebar.selectbox(
    "Execution Mode",
    ["dry_run", "simulation", "camera_preview"],
    index=1 if service.config.app.mode == "simulation" else 0,
)
service.config.app.mode = mode

# Safety Gate Status
st.sidebar.markdown("---")
st.sidebar.markdown("### Safety & Hardware Interlocks")
is_ready = service.controller.is_ready()
if is_ready:
    st.sidebar.success("Controller Ready: ONLINE")
else:
    st.sidebar.error("Controller State: STOPPED / INTERLOCK OPEN")

phys_enabled = service.config.control.physical_actuation_enabled
if not phys_enabled:
    st.sidebar.info("Physical Movement: DISABLED (Simulation Only)")
else:
    st.sidebar.warning("Physical Movement: ENABLED (Supervised)")

# Navigation Tabs
tabs = st.tabs([
    "🔍 Live / Sample Inspection",
    "📊 System Overview & Metrics",
    "📜 Inspection History & Audit",
    "🚨 Safety & Fault Console",
])


# --- TAB 1: Inspection Console ---
with tabs[0]:
    st.subheader("Automated Item Inspection & Closed-Loop Control")

    col_input, col_decision = st.columns([1, 1])

    with col_input:
        st.markdown("#### 1. Image Acquisition")
        source_type = st.radio("Acquisition Source", ["Preset Samples", "File Upload", "Live Camera Capture"], horizontal=True)

        img_to_inspect = None
        source_label = "sample"

        if source_type == "Preset Samples":
            sample_choices = {
                "sample_normal.png (Nominal Machined Bearing)": "samples/sample_normal.png",
                "sample_defect.png (Severe Fracture Gouge)": "samples/sample_defect.png",
                "sample_borderline.png (Tooling Chatter Mark)": "samples/sample_borderline.png",
                "sample_corrupted.png (Defocus / Blur Rejection)": "samples/sample_corrupted.png",
                "sample_overexposed.png (Optical Saturation)": "samples/sample_overexposed.png",
            }
            selected_sample_label = st.selectbox("Select Test Image", list(sample_choices.keys()))
            selected_path = sample_choices[selected_sample_label]
            source_label = selected_path

            if Path(selected_path).exists():
                img_to_inspect = cv2.imread(selected_path)
                st.image(cv2.cvtColor(img_to_inspect, cv2.COLOR_BGR2RGB), caption=f"Selected: {Path(selected_path).name}", use_container_width=True)

        elif source_type == "File Upload":
            uploaded_file = st.file_uploader("Upload Industrial Inspection Image", type=["png", "jpg", "jpeg", "bmp"])
            if uploaded_file is not None:
                file_bytes = np.asarray(bytearray(uploaded_file.read()), dtype=np.uint8)
                img_to_inspect = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
                source_label = uploaded_file.name
                st.image(cv2.cvtColor(img_to_inspect, cv2.COLOR_BGR2RGB), caption=f"Uploaded: {uploaded_file.name}", use_container_width=True)

        else: # Live Camera Capture
            camera_img = st.camera_input("Capture frame from inspection camera")
            if camera_img is not None:
                file_bytes = np.asarray(bytearray(camera_img.read()), dtype=np.uint8)
                img_to_inspect = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
                source_label = "live_camera_0"

        inspect_btn = st.button("Trigger Inspection & Control Loop", type="primary", use_container_width=True)

    with col_decision:
        st.markdown("#### 2. Inference & Closed-Loop Actuation")

        if inspect_btn and img_to_inspect is not None:
            with st.spinner("Processing optical inspection..."):
                try:
                    res = service.inspect_frame_buffer(
                        raw_bgr=img_to_inspect,
                        source_id=source_label,
                        session_id=st.session_state.session_id,
                    )
                    st.session_state.last_result = res
                except Exception as e:
                    st.error(f"Inspection Loop Error: {str(e)}")

        res = st.session_state.last_result

        if res:
            dec = res.prediction.decision
            # Accessible High-Contrast Badges
            if dec == DecisionEnum.PASS:
                st.success(f"### DECISION: PASS\n**Reason Code:** `{res.prediction.reason_code.value}`")
            elif dec == DecisionEnum.REJECT:
                st.error(f"### DECISION: REJECT\n**Reason Code:** `{res.prediction.reason_code.value}`")
            else:
                st.warning(f"### DECISION: REVIEW\n**Reason Code:** `{res.prediction.reason_code.value}`")

            # Metrics row
            m1, m2, m3 = st.columns(3)
            m1.metric("Anomaly Score", f"{res.prediction.score:.4f}")
            m2.metric("Reject Threshold", f"{res.prediction.threshold:.2f}")
            m3.metric("Latency", f"{res.timing_ms.total:.1f} ms")

            # Heatmap / Defect Localization Display
            if res.prediction.heatmap:
                st.markdown("##### Anomaly Reconstruction Heatmap")
                heatmap_arr = np.array(res.prediction.heatmap, dtype=np.float32)
                heatmap_colored = cv2.applyColorMap((heatmap_arr * 255).astype(np.uint8), cv2.COLORMAP_JET)
                st.image(cv2.cvtColor(heatmap_colored, cv2.COLOR_BGR2RGB), caption="Reconstruction Error Spatial Distribution", use_container_width=True)

            # Controller & Verification Feedback
            st.markdown("##### Controller & Physical Verification")
            if res.action:
                st.info(f"**Dispatched Command:** `{res.action['command']}` | **Status:** `{res.action['status']}` | **Ref:** `{res.action.get('controller_ref')}`")
            else:
                st.markdown("*No sort actuation dispatched (Item routed to Review / Hold station)*")

            if res.verification:
                v_stat = res.verification["status"]
                if v_stat == "CONFIRMED":
                    st.success(f"**Verification Feedback:** {v_stat} — {res.verification['evidence']}")
                elif v_stat == "UNKNOWN":
                    st.warning(f"**Verification Feedback:** {v_stat} — Reconcile controller before retry!")
                else:
                    st.error(f"**Verification Feedback:** {v_stat} — {res.verification['evidence']}")

            # Detailed Stage Timings
            with st.expander("Latency Breakdown (ms)"):
                st.json({
                    "capture_ms": res.timing_ms.capture,
                    "preprocess_ms": res.timing_ms.preprocess,
                    "inference_ms": res.timing_ms.inference,
                    "decision_ms": res.timing_ms.decision,
                    "action_ms": res.timing_ms.action,
                    "verification_ms": res.timing_ms.verification,
                    "total_ms": res.timing_ms.total,
                })
        else:
            st.info("Select an image and click 'Trigger Inspection & Control Loop' to begin.")


# --- TAB 2: System Overview & Telemetry ---
with tabs[1]:
    st.subheader("Operational Telemetry & Performance")
    summary = service.metrics.get_summary()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Inspections", summary["total_inspections"])
    col2.metric("Throughput", f"{summary['throughput_per_minute']} / min")
    col3.metric("Review Rate", f"{summary['rates']['review_rate'] * 100:.1f} %")
    col4.metric("Verification Success", f"{summary['rates']['action_success_rate'] * 100:.1f} %")

    st.markdown("#### Decisions Distribution")
    c1, c2, c3 = st.columns(3)
    c1.metric("PASS Count", summary["counts"]["PASS"])
    c2.metric("REJECT Count", summary["counts"]["REJECT"])
    c3.metric("REVIEW Count", summary["counts"]["REVIEW"])

    st.markdown("#### Statistical Latencies (ms)")
    lat_data = summary["latency_ms"]
    st.table({
        "Stage": ["Capture", "Preprocess", "Inference", "Decision", "Control", "Verification", "Total End-to-End"],
        "Count": [lat_data[k]["count"] for k in ["capture", "preprocess", "inference", "decision", "control", "verification", "total_end_to_end"]],
        "Mean (ms)": [round(lat_data[k]["mean"], 2) for k in ["capture", "preprocess", "inference", "decision", "control", "verification", "total_end_to_end"]],
        "p50 (ms)": [round(lat_data[k]["p50"], 2) for k in ["capture", "preprocess", "inference", "decision", "control", "verification", "total_end_to_end"]],
        "p95 (ms)": [round(lat_data[k]["p95"], 2) for k in ["capture", "preprocess", "inference", "decision", "control", "verification", "total_end_to_end"]],
    })

    st.markdown("#### System Resource Utilization")
    r1, r2, r3 = st.columns(3)
    res_info = summary["system_resources"]
    r1.metric("CPU Load", f"{res_info['cpu_percent']} %")
    r2.metric("RAM Used", f"{res_info['memory_used_gb']} GB / {res_info['memory_total_gb']} GB")
    r3.metric("RAM Percent", f"{res_info['memory_percent']} %")


# --- TAB 3: History & Audit Log ---
with tabs[2]:
    st.subheader("Traceable Audit Trail & Records")
    
    col_filter, col_export = st.columns([3, 1])
    with col_filter:
        dec_filter = st.selectbox("Filter by Decision", ["ALL", "PASS", "REJECT", "REVIEW"])
    with col_export:
        st.write("")
        st.write("")
        export_clicked = st.button("Export Audit CSV", use_container_width=True)
        if export_clicked:
            export_path = Path("data/exports/inspection_audit.csv")
            service.repo.export_csv(str(export_path))
            st.success(f"Saved audit log to {export_path}")

    filter_arg = None if dec_filter == "ALL" else dec_filter
    records = service.repo.list_inspections(decision_filter=filter_arg, limit=50)

    if records:
        table_rows = []
        for r in records:
            table_rows.append({
                "Inspection ID": r["id"],
                "Timestamp": r["captured_at"][:19],
                "Source": r["source_id"],
                "Decision": r["decision"]["value"] if r["decision"] else "N/A",
                "Reason Code": r["decision"]["reason_code"] if r["decision"] else "N/A",
                "Score": round(r["model"]["score"], 4) if r["model"] else "N/A",
                "Action": r["action"]["status"] if r["action"] else "NONE",
                "Verification": r["verification"]["status"] if r["verification"] else "N/A",
            })
        st.dataframe(table_rows, use_container_width=True)

        selected_id = st.selectbox("Inspect Full JSON Record Trace", [r["id"] for r in records])
        if selected_id:
            detail = service.repo.get_inspection(selected_id)
            st.json(detail)
    else:
        st.info("No inspection records match the current filter.")


# --- TAB 4: Safety & Fault Console ---
with tabs[3]:
    st.subheader("Cyber-Physical Safety & Fault Management")
    st.warning("⚠️ Critical Industrial Safety Principle: Software stop functions are not a replacement for independent hardware Emergency-Stop circuits.")

    s_col1, s_col2 = st.columns(2)
    with s_col1:
        st.markdown("#### Actuator Interlock Simulation")
        interlock_val = st.toggle("Safety Interlock Open (Guard Tripped)", value=getattr(service.controller, "safety_interlock_open", False))
        if hasattr(service.controller, "safety_interlock_open"):
            service.controller.safety_interlock_open = interlock_val

        st.markdown("#### Fault Injection Testing")
        f_timeout = st.checkbox("Inject Controller Timeout", value=getattr(service.controller, "fault_inject_timeout", False))
        f_reject = st.checkbox("Inject Actuator Rejection", value=getattr(service.controller, "fault_inject_rejection", False))
        f_ver_fail = st.checkbox("Inject Sensor Verification Failure", value=getattr(service.controller, "fault_inject_verification_failure", False))

        if hasattr(service.controller, "fault_inject_timeout"):
            service.controller.fault_inject_timeout = f_timeout
            service.controller.fault_inject_rejection = f_reject
            service.controller.fault_inject_verification_failure = f_ver_fail

    with s_col2:
        st.markdown("#### Software Stop & State Reset")
        if st.button("ACTIVATE SOFTWARE STOP", type="secondary", use_container_width=True):
            service.controller.stop(reason="Operator activated software stop from dashboard")
            st.error("SOFTWARE STOP ACTIVATED. All movement halted.")

        if st.button("RESET FAULTS & RESTORE READY", type="primary", use_container_width=True):
            if hasattr(service.controller, "reset"):
                service.controller.reset()
            if service.state_machine.current_state == SystemState.FAULT:
                service.state_machine.reset_fault(SystemState.READY)
            st.success("Controller and State Machine reset to READY.")
