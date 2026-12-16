# pool-rummy
pool-rummy
# Pool Rummy Web App (101 / 201 Pool & Free Practice)

A mobile-friendly multiplayer-style **13-Card Indian Pool Rummy** web application built with **Python (Flask)**, **SQLite**, and modular **HTML/CSS/JavaScript**.

---

## Project Folder Structure

```text
pool-rummy/
├── app.py               # Main Flask server entry point
├── game_engine.py       # Deck creation, dealing, winner & AI hand evaluation
├── db.py                # SQLite database for wallet balances & match history
├── game_routes.py       # Gameplay APIs (/api/join, /draw, /discard, /drop, /declare)
├── page_routes.py       # HTML pages, static assets, logs & health checks
├── style.css            # Responsive landscape table & card styles
├── sound.js             # Web Audio sound effects (card tap, timer warning, win)
├── rummy_rules.js       # Sequence, Pure Sequence, Set & Deadwood point evaluator
├── game_ui.js           # Card rendering, multi-select, grouping & 58s turn timer
├── game_api.js          # Frontend API calls, Practice/Cash join & wallet sync
├── requirements.txt     # Python dependencies (Flask, Gunicorn)
└── templates/
    ├── base.html        # Main HTML shell combining all game screens
    ├── lobby.html       # Screen 1: Main Lobby (Cash Pool & Free Practice)
    ├── tables.html      # Screen 2: 101 / 201 Pool Table List
    ├── game.html        # Screen 3: Active Gameplay Table & Winner Modal
    ├── logs.html        # Live server & client error logs viewer
    ├── routes.html      # Interactive Routes & API Tester dashboard
    ├── check_code.html  # Python, JS & HTML syntax validator report
    └── return.html      # Automated API health check results
```

---

## Execution Order (How the App Runs)

### 1. Server Startup Order (Backend Python)
1. **`app.py` (1st)** — Initializes the Flask server and registers `page_bp` and `game_bp`.
2. **`game_engine.py` (2nd)** — Sets up active rooms, card decks, dealing logic, and logging.
3. **`db.py` (3rd)** — Initializes `pool_rummy.db` with `users` (wallet) and `match_history` tables.
4. **`page_routes.py` & `game_routes.py` (4th)** — Registers all webpage routes and game APIs.

### 2. Browser Load Order (Frontend HTML & JS)
1. **`templates/base.html` (1st)** — Loads the page shell and includes `lobby.html`, `tables.html`, and `game.html`.
2. **`style.css` (2nd)** — Applies the green felt table and mobile landscape card layout.
3. **`sound.js` (3rd)** — Loads Web Audio sound effects (`playSound`).
4. **`rummy_rules.js` (4th)** — Loads card rank maps and `evaluateGroup()` rules.
5. **`game_ui.js` (5th)** — Loads card rendering, multi-select grouping, `Move Next →`, and the `58s` turn timer.
6. **`game_api.js` (6th)** — Syncs user wallet balance and binds button actions to the Flask APIs.

### 3. Live Gameplay Turn Flow
1. **Start Match:** Clicking **Practice** (`₹0` entry) or **PLAY NOW** (`₹0.5` entry) calls `POST /api/join` to deal 13 cards and pick a Wild Joker.
2. **Draw Card:** Tapping the **Closed Deck** or **Open Deck** calls `POST /api/draw` to add a 14th card.
3. **Arrange Hand:** Tap cards to multi-select, then use **Group Selected**, **Move Next →**, or **Auto Group** to form a **Pure Sequence**, **Sequence**, or **Set**.
4. **Discard or Declare:** Select 1 card and tap **Discard** (`POST /api/discard`) to trigger AI bot turns, or tap **Declare** (`POST /api/declare`) to finish the round.

---

## Available Routes & Diagnostics

| Route | Method | Purpose |
| :--- | :--- | :--- |
| `/` | `GET` | Main Pool Rummy Lobby & Gameplay Table |
| `/routes` | `GET` | Interactive Routes & API Tester Dashboard |
| `/logs` | `GET` | Live Server & Client Error Logs |
| `/check_code` | `GET` | Syntax & HTML Tag Validator |
| `/test-api` | `GET` | Automated End-to-End API Health Check |
| `/api/join` | `POST` | Create a 2P or 6P room and deal cards |
| `/api/draw` | `POST` | Draw a card from Closed or Open deck |
| `/api/discard` | `POST` | Discard 1 card and execute AI bot turns |
| `/api/drop` | `POST` | First Drop (`20/40 PTS`) or Middle Drop (`40/80 PTS`) |
| `/api/declare` | `POST` | Validate show and calculate round/match points |
| `/api/wallet` | `POST` | Fetch or top up persistent SQLite wallet balance |
| `/api/history` | `GET` | Fetch recent completed match history |

---

## Run Locally

```bash
pip install -r requirements.txt
python app.py
```
Open `http://127.0.0.1:5000` in your browser.
