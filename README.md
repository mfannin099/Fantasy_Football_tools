# Fantasy_Football_tools
Tools to help me dominate in fantasy football, for next season Full PPR - Redraft

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your own values:

```bash
cp .env.example .env
```

`.env` holds your ESPN session cookies (`ESPN_S2`, `ESPN_SWID`) and league info.
It's gitignored and must never be committed — see `.env.example` for how to
get the cookie values from a logged-in browser session.

## Usage

```bash
python espn_connect.py
```

This connects to your league and prints each team's name and record, to
confirm the credentials work.
