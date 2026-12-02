"""IMMUNEX web app entry point.   streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="IMMUNEX", page_icon=":material/shield:", layout="wide")

pages = {
    "Overview": [
        st.Page("app_pages/dashboard.py", title="Control Centre", icon=":material/dashboard:", default=True),
        st.Page("app_pages/data_warehouse.py", title="Data & Warehouse", icon=":material/warehouse:"),
    ],
    "Intelligence": [
        st.Page("app_pages/risk_intelligence.py", title="Risk Intelligence", icon=":material/monitor_heart:"),
        st.Page("app_pages/investigation.py", title="Investigation Centre", icon=":material/hub:"),
        st.Page("app_pages/gira_planner.py", title="GIRA Planner", icon=":material/route:"),
    ],
    "Operations": [
        st.Page("app_pages/inspections.py", title="Inspection Console", icon=":material/barcode_scanner:"),
        st.Page("app_pages/reconciliation.py", title="Reconciliation", icon=":material/fact_check:"),
    ],
    "Research": [
        st.Page("app_pages/simulation_lab.py", title="Simulation Lab", icon=":material/science:"),
        st.Page("app_pages/evaluation.py", title="Evaluation & Reports", icon=":material/query_stats:"),
    ],
}
st.navigation(pages).run()
