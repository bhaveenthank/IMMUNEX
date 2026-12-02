"""Bits shared by all pages."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from immunex import types as T  # noqa: E402
from immunex.demo.world import DemoWorld  # noqa: E402

TYPE_COLORS = {"record": "#0f766e", "event": "#64748b", "bin": "#a16207", "sku": "#7c3aed", "order": "#2563eb",
               "observation": "#16a34a", "incident": "#dc2626", "hypothesis": "#ea580c"}


def world() -> DemoWorld:
    if "world" not in st.session_state:
        with st.spinner("Building the demo warehouse and letting IMMUNEX run two normal days..."):
            st.session_state.world = DemoWorld()
    return st.session_state.world


def reset_world(dataset="synthetic"):
    with st.spinner("Resetting..."):
        st.session_state.world = DemoWorld(dataset=dataset)
    for k in ["session_plan", "compare"]:
        st.session_state.pop(k, None)


def header(title, subtitle=None):
    w = world()
    c1, c2 = st.columns([3, 1])
    c1.title(title)
    if subtitle:
        c1.caption(subtitle)
    with c2:
        st.metric("Warehouse clock", T.fmt_time(w.now))
        src = "synthetic demo warehouse" if w.dataset == "synthetic" else ("footwear (semi-synthetic)" if w.dataset == "footwear" else "your CSV import")
        st.caption(f"Data: {src}")
    return w


def rec_label(rec):
    return f"{rec[0]} @ {rec[1]}"
