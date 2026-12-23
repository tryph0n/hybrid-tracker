import streamlit as st

st.title("A page that raises")
raise RuntimeError("broken on purpose")
