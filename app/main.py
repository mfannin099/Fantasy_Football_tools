"""The draft tool's front end. Run it with:

    uv run streamlit run app/main.py

Look back reads the files steps 2-4 save, and Draft board step 7's, so run the
steps first. Each page is its own file in app/.
"""

import streamlit as st

st.set_page_config(page_title="Fantasy Football tools", layout="wide")
st.navigation(
    [
        st.Page("look_back.py", title="Look back"),
        st.Page("draft_board.py", title="Draft board"),
    ]
).run()
