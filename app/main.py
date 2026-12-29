"""The draft tool's front end. Run it with:

    uv run streamlit run app/main.py

The pages read the files the numbered scripts save, so run those first: the
Instructions page says which. Each page is its own file in app/, and shared.py holds what they share.
"""

import streamlit as st
from shared import choose_person

st.set_page_config(
    page_title="Fantasy football draft tool",
    page_icon=":material/sports_football:",
    layout="wide",
)
page = st.navigation(
    [
        st.Page("home.py", title="Home", icon=":material/home:", default=True),
        st.Page("look_back.py", title="Look back", icon=":material/history:"),
        st.Page("draft_board.py", title="Draft board", icon=":material/assignment:"),
        st.Page("instructions.py", title="Instructions", icon=":material/terminal:"),
    ]
)
choose_person()
page.run()
