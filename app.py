import pandas as pd
import streamlit as st
from analyst import DroneSecurityAnalyst
from data import SIMULATED_MISSION

st.set_page_config(page_title="FlytBase Drone Security Analyst", layout="wide")

st.title("FlytBase — Drone Security Analyst Agent")
st.caption("Simulated telemetry + video frame indexing, cross-frame reasoning, real-time alerts, and Q&A.")

@st.cache_resource
def load_analyst():
    agent = DroneSecurityAnalyst(db_path=":memory:")
    agent.ingest_frames(SIMULATED_MISSION)
    return agent

agent = load_analyst()
all_frames = agent.get_all_frames()
all_alerts = agent.get_alerts()

# Top metrics
c1, c2, c3, c4 = st.columns(4)
c1.metric("Indexed Frames", len(all_frames))
c2.metric("Active Alerts", len(all_alerts))
c3.metric("High Severity Alerts", sum(1 for a in all_alerts if a["severity"] == "HIGH"))
c4.metric("Lowest Battery", f"{min(f['battery_pct'] for f in all_frames)}%")

# One-sentence AI summary
st.info(f"**Mission Summary:** {agent.generate_summary()}")

tab1, tab2, tab3, tab4 = st.tabs(["Security Alerts", "Indexed Frame Search", "Full Event Logs", "Ask the Agent (Q&A)"])

with tab1:
    st.subheader("Triggered Security & Safety Alerts")
    for a in all_alerts:
        if a["severity"] == "HIGH":
            st.error(f"**[{a['severity']}] {a['rule_triggered']}** — {a['message']}")
        elif a["severity"] == "MEDIUM":
            st.warning(f"**[{a['severity']}] {a['rule_triggered']}** — {a['message']}")
        else:
            st.info(f"**[{a['severity']}] {a['rule_triggered']}** — {a['message']}")

with tab2:
    st.subheader("Query Frame-by-Frame Index")
    col1, col2, col3, col4 = st.columns(4)
    obj_choice = col1.selectbox("Filter by Object", ["all", "truck", "person", "van", "vehicle"])
    zone_choice = col2.selectbox("Filter by Zone", ["all", "main_gate", "garage", "loading_dock", "perimeter_north"])
    t_start = col3.text_input("Start Time (HH:MM)", "00:00")
    t_end = col4.text_input("End Time (HH:MM)", "23:59")

    filtered = agent.query_frames(obj_choice, zone_choice, t_start, t_end)
    st.write(f"Showing **{len(filtered)}** matching frame(s):")
    st.dataframe(
        pd.DataFrame(filtered)[["frame_id", "timestamp", "zone", "altitude_m", "battery_pct", "activity", "objects", "description"]],
        use_container_width=True,
    )

with tab3:
    st.subheader("Aligned Telemetry & Video Event Logs")
    st.dataframe(
        pd.DataFrame(all_frames)[["frame_id", "timestamp", "zone", "lat", "lon", "altitude_m", "battery_pct", "description"]],
        use_container_width=True,
    )

with tab4:
    st.subheader("Follow-Up Questions")
    user_q = st.text_input("Ask about the mission (e.g., 'What objects were in the video?' or 'Show truck events')")
    if user_q:
        st.success(agent.answer_question(user_q))