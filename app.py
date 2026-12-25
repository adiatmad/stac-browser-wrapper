"""The old Streamlit version. It only shows where the tool lives now."""
import streamlit as st

PAGE = "https://adiatmad.github.io/stac-browser-wrapper/"

st.set_page_config(page_title="This tool has moved")
st.title("This tool has moved")
st.write("The new page opens at once and never falls asleep. It has the same disasters, images and map links.")
st.link_button("Open the new page", PAGE, type="primary")
st.write(f"Please change your bookmark: {PAGE}")
