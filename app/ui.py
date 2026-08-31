"""Helpdesk UI - customer chat plus an ops dashboard showing agent decisions."""
import json
import requests
import streamlit as st

API = "http://localhost:8000"

st.set_page_config(
    page_title="Nimbus Support - autonomous agent",
    page_icon="🎧",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', system-ui, sans-serif; }
    .block-container { padding-top: 1.5rem; padding-bottom: 5rem; max-width: 1100px; }

    .hero {
        text-align: center; padding: 1.75rem 1rem; border-radius: 18px;
        background: linear-gradient(135deg, #7c3aed 0%, #2563eb 50%, #0891b2 100%);
        margin-bottom: 1.25rem; color: white;
        box-shadow: 0 20px 60px -20px rgba(37, 99, 235, 0.4);
    }
    .hero h1 { font-size: 2.2rem; font-weight: 800; margin: 0; }
    .hero p { font-size: 0.95rem; opacity: 0.95; margin: 0.4rem 0 0; }

    .tool-trace {
        padding: 0.55rem 0.9rem; border-radius: 8px; margin: 0.3rem 0;
        background: rgba(37, 99, 235, 0.07);
        border-left: 3px solid #2563eb;
        font-size: 0.82rem; font-family: ui-monospace, monospace;
    }
    .tool-trace.escalate { background: rgba(220, 38, 38, 0.07); border-color: #dc2626; }
    .tool-trace.end { background: rgba(5, 150, 105, 0.07); border-color: #059669; }

    .outcome-pill {
        display: inline-block; padding: 0.3rem 0.9rem; border-radius: 999px;
        font-size: 0.8rem; font-weight: 600; margin-top: 0.5rem;
    }
    .outcome-resolved { background: rgba(5,150,105,0.15); color: #059669; }
    .outcome-escalated { background: rgba(220,38,38,0.15); color: #dc2626; }

    .stButton > button { border-radius: 10px; font-weight: 600; }
    </style>
    """,
    unsafe_allow_html=True,
)

for k, v in [("messages", []), ("conv_id", None), ("traces", []), ("outcome", None)]:
    if k not in st.session_state:
        st.session_state[k] = v

st.markdown(
    """
    <div class="hero">
        <h1>🎧 Nimbus Support</h1>
        <p>An agent that searches, answers, and knows when to hand off to a human.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- Sidebar ---
with st.sidebar:
    st.markdown("### 📚 Knowledge base")
    try:
        stats = requests.get(f"{API}/kb/stats", timeout=5).json()
        st.metric("Indexed chunks", stats["chunks"])
    except Exception as e:
        st.error(f"Backend unreachable: {e}")
        st.stop()

    if st.button("🔄 Rebuild index", use_container_width=True):
        with st.spinner("Re-indexing kb/ ..."):
            r = requests.post(f"{API}/index", timeout=300)
        if r.ok:
            st.success(f"Indexed {r.json()['chunks']} chunks from {r.json()['files']} files")
            st.rerun()
        else:
            st.error(r.text)
    st.caption("Edit the .md files in `kb/` then rebuild to update what the agent knows.")

    st.divider()
    st.markdown("### 🛠️ Agent tools")
    st.caption("**search_knowledge_base** — look up an answer")
    st.caption("**escalate_to_human** — create a ticket")
    st.caption("**end_conversation** — close it out")

    st.divider()
    if st.button("💬 New conversation", use_container_width=True):
        for k, v in [("messages", []), ("conv_id", None), ("traces", []), ("outcome", None)]:
            st.session_state[k] = v
        st.rerun()

tab_chat, tab_dash = st.tabs(["💬 Customer chat", "📊 Ops dashboard"])

# ============================================================
# CHAT
# ============================================================
with tab_chat:
    if not st.session_state.messages:
        st.info(
            "Try: *What's your refund policy?* · *Do you have a Linux app?* · "
            "*Give me a discount because I'm a student* · *Reset my password for me*"
        )

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "🎧"):
            st.markdown(msg["content"])

    if st.session_state.outcome:
        cls = f"outcome-{st.session_state.outcome}"
        label = "✅ Resolved" if st.session_state.outcome == "resolved" else "🚨 Escalated to human"
        st.markdown(f'<span class="outcome-pill {cls}">{label}</span>', unsafe_allow_html=True)

    disabled = st.session_state.outcome is not None
    if prompt := st.chat_input("Ask about billing, your account, or the product...", disabled=disabled):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(prompt)

        with st.chat_message("assistant", avatar="🎧"):
            trace_box = st.container()
            reply_box = st.empty()
            reply_box.markdown("_thinking..._")

            try:
                with requests.post(
                    f"{API}/message",
                    json={
                        "conversation_id": st.session_state.conv_id,
                        "history": st.session_state.messages,
                    },
                    stream=True,
                    timeout=300,
                ) as r:
                    if not r.ok:
                        reply_box.error(f"Backend error {r.status_code}: {r.text}")
                        st.stop()
                    for line in r.iter_lines():
                        if not line or not line.startswith(b"data:"):
                            continue
                        ev = json.loads(line[len(b"data:"):].strip())
                        t = ev.get("type")

                        if t == "conversation_id":
                            st.session_state.conv_id = ev["id"]

                        elif t == "tool_start":
                            tool = ev["tool"]
                            cls = {"escalate_to_human": "escalate", "end_conversation": "end"}.get(tool, "")
                            args_preview = json.dumps(ev["arguments"])[:120]
                            html = f'<div class="tool-trace {cls}">🔧 <b>{tool}</b> {args_preview}</div>'
                            trace_box.markdown(html, unsafe_allow_html=True)
                            st.session_state.traces.append(html)

                        elif t == "message":
                            reply_box.markdown(ev["content"])
                            st.session_state.messages.append(
                                {"role": "assistant", "content": ev["content"]}
                            )
                            if ev.get("outcome"):
                                st.session_state.outcome = ev["outcome"]
                                st.rerun()

                        elif t == "error":
                            reply_box.error(ev["message"])
            except Exception as e:
                reply_box.error(f"Backend unreachable: {e}")

# ============================================================
# DASHBOARD
# ============================================================
with tab_dash:
    try:
        a = requests.get(f"{API}/analytics", timeout=10).json()
    except Exception as e:
        st.error(f"Could not load analytics: {e}")
        a = None

    if a:
        c1, c2, c3, c4 = st.columns(4)
        total = a["total"] or 0
        resolved = a["resolved"] or 0
        escalated = a["escalated"] or 0
        rate = f"{(resolved / total * 100):.0f}%" if total else "—"
        c1.metric("Conversations", total)
        c2.metric("Resolved", resolved)
        c3.metric("Escalated", escalated)
        c4.metric("Resolution rate", rate)

        st.divider()
        col_l, col_r = st.columns([1, 1])

        with col_l:
            st.markdown("#### Tool usage")
            if a["tool_usage"]:
                st.bar_chart(
                    {t["tool"]: t["n"] for t in a["tool_usage"]},
                    horizontal=True,
                )
            else:
                st.caption("No tool calls logged yet.")

        with col_r:
            st.markdown("#### 🚨 Recent escalations")
            st.caption("These are your knowledge-base gaps. Patterns here tell you what to write next.")
            if a["recent_escalations"]:
                for e in a["recent_escalations"][:8]:
                    conf = e.get("kb_confidence", "unknown")
                    icon = {"likely": "🟡", "unlikely": "🔴", "unknown": "⚪"}.get(conf, "⚪")
                    with st.expander(f"{icon} {(e.get('original_question') or 'no question')[:60]}"):
                        st.markdown(f"**Reason:** {e.get('reason','')}")
                        st.markdown(f"**KB likely has answer:** {conf}")
                        st.caption(e.get("ts", ""))
            else:
                st.caption("No escalations yet.")

st.markdown(
    """
    <div style="text-align:center;margin-top:3rem;padding-top:2rem;border-top:1px solid rgba(148,163,184,0.15);opacity:0.6;font-size:0.85rem">
        Built with Ollama · ChromaDB · SQLite · FastAPI · Streamlit ·
        <a href="https://github.com/manishl-afk/support-agent" style="color:inherit">GitHub</a>
    </div>
    """,
    unsafe_allow_html=True,
)
