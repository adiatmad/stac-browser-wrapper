import streamlit as st

st.set_page_config(page_title="OAM Preflight", layout="wide")
st.title("OAM preflight")
st.caption(
    "This workflow moved to the main app: open More tools, then Prepare a local file."
)
st.page_link("app.py", label="Open the main app", icon="🛰️")
st.info(
    "Paste your local raster path there, run the generated commands in "
    "QGIS / OSGeo4W Shell, paste the GDAL JSON report, and follow the OAM guidance."
)
