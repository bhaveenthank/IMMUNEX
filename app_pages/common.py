"""Bits shared by all pages."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app_pages import ui  # noqa: E402
from immunex import types as T  # noqa: E402,F401
from immunex.demo.world import DemoWorld  # noqa: E402

TYPE_COLORS = {"record": ui.TEAL, "event": "#9aabb0", "bin": "#c98417", "sku": ui.VIOLET, "order": "#3b82c4",
               "observation": ui.GREEN, "incident": ui.RED, "hypothesis": ui.CORAL}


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


def page(title, subtitle, crumb):
    """Standard page start: css (again, safe when a page runs alone in tests) + header. Returns the world."""
    ui.setup()
    w = world()
    ui.header(title, subtitle, crumb, w)
    return w


def rec_label(rec):
    return f"{rec[0]} @ {rec[1]}"
