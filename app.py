import os
import random
import logging
import traceback
from collections import deque
from flask import Flask, send_file, request, jsonify
import check_code

server_logs = deque(maxlen=200)

class MemoryLogHandler(logging.Handler):
    def emit(self, record):
        server_logs.append(self.format(record))

logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s: %(message)s')
logger = logging.getLogger(__name__)
mem_handler = MemoryLogHandler()
mem_handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s'))
logger.addHandler(mem_handler)

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def find_file(filename):
    for root, dirs, files in os.walk(BASE_DIR):
        if '.venv' in root or '.git' in root:
            continue
        if filename in files:
            return os.path.join(root, filename)
    return None

SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
BOT_NAMES = ['Aynal Hoque', 'Tanya Ashish', 'BusSsineS MEn', 'Vikram_99', 'Priya_R']

rooms = {}

def create_deck(num_decks=1):
    deck = []
    for _ in range(num_decks):
        for s in SUITS:
            for r in RANKS:
                deck.append({'suit': s, 'rank': r, 'id': f"{r}{s}_{random.randint(1000,9999)}"})
        deck.append({'suit': 'JOKER', 'rank': 'PJ', 'id': f"PJ_{random.randint(1000,9999)}"})
    random.shuffle(deck)
    return deck

def deal_new_round(room):
    deck = create_deck(1 if room['max_players'] == 2 else 2)
    wild_joker = deck.pop()
    while wild_joker['suit'] == 'JOKER':
        deck.insert(0, wild_joker)
        wild_joker = deck.pop()
    open_top = deck.pop()

    for p in room['players']:
        if not p.get('eliminated'):
            p['hand'] = [deck.pop() for _ in range(13)]

    room['deck'] = deck
    room['open_deck'] = [open_top]
    room['wild_joker'] = wild_joker

@app.errorhandler(404)
def handle_404(e):
    logger.warning(f"404 Not Found: {request.path}")
    return jsonify({'error': f'Route {request.path} not found'}), 404

@app.errorhandler(Exception)
def handle_exception(e):
    err_trace = traceback.format_exc()
    logger.error(f"Server Error: {err_trace}")
    return jsonify({'error': str(e), 'trace': err_trace}), 500

@app.route('/')
def index():
    html_path = find_file('index.html')
    if html_path:
        logger.info(f"GET / -> Serving {html_path}")
        return send_file(html_path)
    all_files = []
    for root, dirs, files in os.walk(BASE_DIR):
        if '.venv' not in root and '.git' not in root:
            for f in files:
                all_files.append(os.path.relpath(os.path.join(root, f), BASE_DIR))
    return jsonify({'error': 'index.html not found anywhere in repo', 'files_on_server': all_files}), 404

@app.route('/game.js')
@app.route('/static/game.js')
def serve_game_js():
    js_path = find_file('game.js')
    if js_path:
        return send_file(js_path, mimetype='application/javascript')
    return jsonify({'error': 'game.js not found anywhere in repo'}), 404

@app.route('/logs')
@app.route('/api/logs')
def view_logs():
    logs_text = "\n".join(server_logs) if server_logs else "No logs recorded yet. Open / and play a round first."
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Pool Rummy Server Logs</title>
  <style>
    body {{ background: #0b0f19; color: #38bdf8; font-family: monospace; padding: 14px; margin: 0; }}
    .bar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
    button {{ background: #2563eb; color: #fff; border: none; padding: 8px 14px; border-radius: 6px; font-weight: bold; cursor: pointer; }}
    pre {{ background: #111827; padding: 12px; border-radius: 8px; overflow-x: auto; white-space: pre-wrap; font-size: 12px; border: 1px solid #1f2937; }}
  </style>
</head>
<body>
  <div class="bar">
    <strong>Pool Rummy Live Logs</strong>
    <div>
      <button onclick="location.reload()">Refresh</button>
      <button style="background:#4caf50;" onclick="location.href='/'">Back to Game</button>
    </div>
  </div>
  <pre>{logs_text}</pre>
</body>
</html>"""

@app.route('/api/client-log', methods=['POST'])
def api_client_log():
    data = request.json or {}
    logger.warning(f"[CLIENT] {data.get('msg', '')}")
    return jsonify({'ok': True})

@app.route('/api/join', methods=['POST'])
def api_join():
    data = request.json or {}
    pool_type = int(data.get('pool_type', 101))
    max_players = int(data.get('max_players', 2))
    username = data.get('username', f"USER_{random.randint(10000,99999)}")
    room_id = f"room_{random.randint(100000,999999)}"

    players = [{'name': username, 'hand': [], 'pts': 0, 'is_bot': False, 'eliminated': False}]
    bot_pool = BOT_NAMES[:]
    random.shuffle(bot_pool)
    while len(players) < max_players:
        bname = bot_pool.pop() if bot_pool else f"BOT_{random.randint(100,999)}"
        players.append({'name': bname, 'hand': [], 'pts': 0, 'is_bot': True, 'eliminated': False})

    rooms[room_id] = {
        'pool_limit': pool_type,
        'max_players': max_players,
        'players': players,
        'deck': [],
        'open_deck': [],
        'wild_joker': None
    }
    deal_new_round(rooms[room_id])
    room = rooms[room_id]
    logger.info(f"Created room {room_id} ({pool_type} Pool, {max_players}P) for {username}")

    return jsonify({
        'room_id': room_id,
        'pool_limit': pool_type,
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot'], 'eliminated': p['eliminated']} for p in players],
        'hand': players[0]['hand'],
        'wild_joker': room['wild_joker'],
        'open_top': room['open_deck'][-1]
    })

@app.route('/api/draw', methods=['POST'])
def api_draw():
    data = request.json or {}
    room_id = data.get('room_id')
    room = rooms.get(room_id)
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    user = room['players'][0]
    if len(user['hand']) != 13:
        return jsonify({'error': f'Invalid hand size ({len(user["hand"])})'}), 400

    source = data.get('source', 'closed')
    if source == 'open' and room['open_deck']:
        card = room['open_deck'].pop()
    else:
        if not room['deck'] and len(room['open_deck']) > 1:
            top = room['open_deck'].pop()
            room['deck'] = room['open_deck']
            random.shuffle(room['deck'])
            room['open_deck'] = [top]
        card = room['deck'].pop()

    user['hand'].append(card)
    logger.info(f"[{room_id}] {user['name']} drew {card['rank']}{card['suit']} from {source}")
    return jsonify({
        'card': card,
        'open_top': room['open_deck'][-1] if room['open_deck'] else None
    })

@app.route('/api/discard', methods=['POST'])
def api_discard():
    data = request.json or {}
    room_id = data.get('room_id')
    room = rooms.get(room_id)
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    user = room['players'][0]
    if len(user['hand']) != 14:
        return jsonify({'error': 'Draw a card first'}), 400

    card_id = data.get('card_id')
    discarded = next((c for c in user['hand'] if c['id'] == card_id), None)
    if not discarded:
        return jsonify({'error': 'Card not found'}), 400

    user['hand'].remove(discarded)
    room['open_deck'].append(discarded)
    logger.info(f"[{room_id}] {user['name']} discarded {discarded['rank']}{discarded['suit']}")

    bot_actions = []
    wild_rank = room['wild_joker']['rank']
    for bot in room['players'][1:]:
        if bot.get('eliminated'):
            continue
        if not room['deck'] and len(room['open_deck']) > 1:
            top = room['open_deck'].pop()
            room['deck'] = room['open_deck']
            random.shuffle(room['deck'])
            room['open_deck'] = [top]
        if room['deck']:
            bot['hand'].append(room['deck'].pop())

        non_jokers = [c for c in bot['hand'] if c['rank'] != wild_rank and c['suit'] != 'JOKER']
        bot_discard = random.choice(non_jokers if non_jokers else bot['hand'])
        bot['hand'].remove(bot_discard)
        room['open_deck'].append(bot_discard)
        bot_actions.append(f"{bot['name']} discarded {bot_discard['rank']}{bot_discard['suit']}")

    return jsonify({
        'open_top': room['open_deck'][-1],
        'last_bot_action': bot_actions[-1] if bot_actions else ''
    })

@app.route('/api/declare', methods=['POST'])
def api_declare():
    data = request.json or {}
    room_id = data.get('room_id')
    room = rooms.get(room_id)
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    is_valid_show = bool(data.get('is_valid', False))
    pool_limit = room['pool_limit']

    if is_valid_show:
        for bot in room['players'][1:]:
            if not bot.get('eliminated'):
                bot['pts'] += random.randint(15, 65)
                if bot['pts'] >= pool_limit:
                    bot['eliminated'] = True
        message = "VALID SHOW! You scored 0 PTS."
    else:
        penalty = 80
        room['players'][0]['pts'] += penalty
        if room['players'][0]['pts'] >= pool_limit:
            room['players'][0]['eliminated'] = True
        message = f"INVALID SHOW! +{penalty} penalty points added."

    logger.info(f"[{room_id}] Declare: {message}")
    deal_new_round(room)

    return jsonify({
        'message': message,
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot'], 'eliminated': p['eliminated']} for p in room['players']],
        'hand': room['players'][0]['hand'],
        'wild_joker': room['wild_joker'],
        'open_top': room['open_deck'][-1]
    })
    

@app.route('/check_code')
@app.route('/check-code')
def route_check_code():
    output = check_code.run_checks()
    return f"<pre style='background:#0b0f19;color:#38bdf8;padding:16px;font-family:monospace;font-size:13px;'>{output}</pre>"
    

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
