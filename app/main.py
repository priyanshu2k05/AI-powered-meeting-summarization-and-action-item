"""Minimal hello-world Streamlit application skeleton (Phase 1)."""

import streamlit as st

st.set_page_config(
    page_title="AI Meeting Summarizer & Action Items",
    layout="wide",
)

st.title("AI-Powered Meeting Summarization & Action Item Extraction")
st.caption("Phase 1 skeleton — transcription and LLM extraction will be wired in Phases 2–4.")

st.subheader("Upload Meeting Audio or Transcript")
st.file_uploader(
    "Placeholder upload area (audio or .txt / .vtt / .srt)",
    type=["mp3", "wav", "m4a", "ogg", "txt", "vtt", "srt"],
    disabled=True,
    help="Processing will be enabled in Phases 2–4.",
)
