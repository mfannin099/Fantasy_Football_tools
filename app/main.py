"""The draft tool's front end. Run it with:

    uv run streamlit run app/main.py

It only reads the files steps 1-4 save, so run those first. Each page is its
own file in app/.
"""

import streamlit as st

st.set_page_config(page_title="Fantasy Football tools", layout="wide")
st.navigation([st.Page("look_back.py", title="Look back")]).run()
