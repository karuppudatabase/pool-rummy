import os
import random
import logging
import traceback
from collections import deque
from flask import Flask, send_file, render_template, request, jsonify
import py_compile
from html.parser import HTMLParser

try:
    import check_code
except ImportError:
    check_code = None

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
    room['turns_played'] = 0

def check_match_winner(room):
    active_players = [p for p in room['players'] if not p.get('eliminated')]
    if len(active_players) == 1:
        return active_players[0]
    if len(active_players) == 0:
        return min(room['players'], key=lambda p: p['pts'])
    return None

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
        return send_file(html_path)
    return jsonify({'error': 'index.html not found'}), 404

@app.route('/game.js')
@app.route('/static/game.js')
def serve_game_js():
    js_path = find_file('game.js')
    if js_path:
        return send_file(js_path, mimetype='application/javascript')
    return jsonify({'error': 'game.js not found'}), 404



@app.route('/logs')
@app.route('/api/logs')
def view_logs():
    logs_text = "\n".join(server_logs) if server_logs else "No logs recorded yet."
    return f"""<!DOCTYPE html>
<html>
<head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Logs</title></head>
<body style="background:#0b0f19;color:#38bdf8;font-family:monospace;padding:14px;">
  <button onclick="location.reload()">Refresh</button>
  <button onclick="location.href='/'">Back to Game</button>
  <pre style="margin-top:12px;white-space:pre-wrap;">{logs_text}</pre>
</body></html>"""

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
    prize = float(data.get('prize', 0.85 if max_players == 2 else 2.55))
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
        'prize': prize,
        'players': players,
        'deck': [],
        'open_deck': [],
        'wild_joker': None,
        'turns_played': 0
    }
    deal_new_round(rooms[room_id])
    room = rooms[room_id]
    logger.info(f"Created room {room_id} ({pool_type} Pool, {max_players}P, Prize ₹{prize})")

    return jsonify({
        'room_id': room_id,
        'pool_limit': pool_type,
        'prize': prize,
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot'], 'eliminated': p['eliminated']} for p in players],
        'hand': players[0]['hand'],
        'wild_joker': room['wild_joker'],
        'open_top': room['open_deck'][-1]
    })

@app.route('/api/draw', methods=['POST'])
def api_draw():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    user = room['players'][0]
    if len(user['hand']) != 13:
        return jsonify({'error': 'Already drew a card'}), 400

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
    room['turns_played'] += 1
    return jsonify({
        'card': card,
        'open_top': room['open_deck'][-1] if room['open_deck'] else None,
        'turns_played': room['turns_played']
    })

@app.route('/api/discard', methods=['POST'])
def api_discard():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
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

@app.route('/api/drop', methods=['POST'])
def api_drop():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    pool_limit = room['pool_limit']
    is_first_drop = (room['turns_played'] == 0)
    if pool_limit == 101:
        penalty = 20 if is_first_drop else 40
    else:
        penalty = 40 if is_first_drop else 80

    drop_label = "First Drop" if is_first_drop else "Middle Drop"
    user = room['players'][0]
    user['pts'] += penalty
    if user['pts'] >= pool_limit:
        user['eliminated'] = True

    for bot in room['players'][1:]:
        if not bot.get('eliminated'):
            bot['pts'] += random.randint(0, 25)
            if bot['pts'] >= pool_limit:
                bot['eliminated'] = True

    winner = check_match_winner(room)
    if not winner:
        deal_new_round(room)

    return jsonify({
        'message': f"{drop_label}: +{penalty} PTS added.",
        'match_over': winner is not None,
        'winner': winner['name'] if winner else None,
        'prize': room['prize'],
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot'], 'eliminated': p['eliminated']} for p in room['players']],
        'hand': user['hand'],
        'wild_joker': room['wild_joker'],
        'open_top': room['open_deck'][-1]
    })

@app.route('/api/declare', methods=['POST'])
def api_declare():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    is_valid_show = bool(data.get('is_valid', False))
    pool_limit = room['pool_limit']

    if is_valid_show:
        for bot in room['players'][1:]:
            if not bot.get('eliminated'):
                bot['pts'] += random.randint(25, 75)
                if bot['pts'] >= pool_limit:
                    bot['eliminated'] = True
        message = "VALID SHOW! You scored 0 PTS."
    else:
        penalty = 80
        room['players'][0]['pts'] += penalty
        if room['players'][0]['pts'] >= pool_limit:
            room['players'][0]['eliminated'] = True
        message = f"INVALID SHOW! +{penalty} penalty points added."

    winner = check_match_winner(room)
    if not winner:
        deal_new_round(room)

    return jsonify({
        'message': message,
        'match_over': winner is not None,
        'winner': winner['name'] if winner else None,
        'prize': room['prize'],
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot'], 'eliminated': p['eliminated']} for p in room['players']],
        'hand': room['players'][0]['hand'],
        'wild_joker': room['wild_joker'],
        'open_top': room['open_deck'][-1]
    })

import py_compile
from html.parser import HTMLParser

class TagValidator(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []
        self.void_tags = {'meta', 'link', 'br', 'hr', 'img', 'input'}

    def handle_starttag(self, tag, attrs):
        if tag not in self.void_tags:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in self.void_tags:
            return
        if not self.stack:
            self.errors.append(f"Line {self.getpos()[0]}: Unexpected closing tag </{tag}>")
        elif self.stack[-1][0] != tag:
            open_tag, open_line = self.stack.pop()
            self.errors.append(f"Line {self.getpos()[0]}: Expected </{open_tag}> (opened at line {open_line}), found </{tag}>")
        else:
            self.stack.pop()

@app.route('/run_checks')
def run_built_in_checks():
    report = []
    for root, dirs, files in os.walk(BASE_DIR):
        if '.venv' in root or '.git' in root:
            continue
        for f in files:
            full_path = os.path.join(root, f)
            rel_path = os.path.relpath(full_path, BASE_DIR)
            if f.endswith('.py'):
                try:
                    py_compile.compile(full_path, doraise=True)
                    report.append(f"[OK] {rel_path}")
                except py_compile.PyCompileError as e:
                    report.append(f"[ERROR] {rel_path}: {e.msg}")
            elif f.endswith('.html'):
                with open(full_path, 'r', encoding='utf-8') as file:
                    content = file.read()
                parser = TagValidator()
                parser.feed(content)
                for unclosed_tag, line_no in parser.stack:
                    parser.errors.append(f"Line {line_no}: Unclosed <{unclosed_tag}> tag")
                report.append(f"[ERROR] {rel_path}: {parser.errors}" if parser.errors else f"[OK] {rel_path}")
            elif f.endswith('.js'):
                with open(full_path, 'r', encoding='utf-8') as file:
                    js_code = file.read()
                if '```' in js_code:
                    report.append(f"[ERROR] {rel_path}: Contains stray backticks (```)")
                elif js_code.count('{') != js_code.count('}'):
                    report.append(f"[ERROR] {rel_path}: Mismatched braces {{ vs }}")
                else:
                    report.append(f"[OK] {rel_path}")
    return "<pre style='background:#0b0f19;color:#38bdf8;padding:16px;font-family:monospace;'>" + "\n".join(report) + "</pre>"



class TagValidator(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []
        self.void_tags = {'meta', 'link', 'br', 'hr', 'img', 'input'}

    def handle_starttag(self, tag, attrs):
        if tag not in self.void_tags:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in self.void_tags:
            return
        if not self.stack:
            self.errors.append(f"Line {self.getpos()[0]}: Unexpected closing tag </{tag}>")
        elif self.stack[-1][0] != tag:
            open_tag, open_line = self.stack.pop()
            self.errors.append(f"Line {self.getpos()[0]}: Expected </{open_tag}> (opened at line {open_line}), found </{tag}>")
        else:
            self.stack.pop()

@app.route('/check_code')
@app.route('/check-code')
def route_check_code():
    report = []
    for root, dirs, files in os.walk(BASE_DIR):
        if '.venv' in root or '.git' in root:
            continue
        for f in files:
            full_path = os.path.join(root, f)
            rel_path = os.path.relpath(full_path, BASE_DIR)

            if f.endswith('.py'):
                try:
                    py_compile.compile(full_path, doraise=True)
                    report.append(f"[OK] {rel_path}")
                except py_compile.PyCompileError as e:
                    report.append(f"[ERROR] {rel_path}: {e.msg}")

            elif f.endswith('.html'):
                with open(full_path, 'r', encoding='utf-8') as file:
                    content = file.read()
                parser = TagValidator()
                parser.feed(content)
                for unclosed_tag, line_no in parser.stack:
                    parser.errors.append(f"Line {line_no}: Unclosed <{unclosed_tag}> tag")
                if parser.errors:
                    report.append(f"[ERROR] {rel_path}:\n  " + "\n  ".join(parser.errors))
                else:
                    report.append(f"[OK] {rel_path}")

            elif f.endswith('.js'):
                with open(full_path, 'r', encoding='utf-8') as file:
                    js_code = file.read()
                if '```' in js_code:
                    report.append(f"[ERROR] {rel_path}: Contains stray backticks (```)")
                elif js_code.count('{') != js_code.count('}'):
                    report.append(f"[ERROR] {rel_path}: Mismatched curly braces {{ ({js_code.count('{')}) vs }} ({js_code.count('}')})")
                else:
                    report.append(f"[OK] {rel_path}")

    output = "\n".join(report) if report else "No .py, .html, or .js files found."
    return f"<pre style='background:#0b0f19;color:#38bdf8;padding:16px;font-family:monospace;font-size:13px;'>{output}</pre>"
@app.route('/test-api')
@app.route('/test_api')
def test_all_apis():
    results = []
    with app.test_client() as client:
        # 1. Test /api/join
        res_join = client.post('/api/join', json={'pool_type': 101, 'max_players': 2, 'prize': 0.85, 'username': 'TEST_USER'})
        join_data = res_join.get_json() or {}
        room_id = join_data.get('room_id')
        results.append(f"[{'OK' if res_join.status_code == 200 and room_id else 'FAIL'}] POST /api/join -> HTTP {res_join.status_code} (room_id={room_id})")

        if room_id:
            # 2. Test /api/draw
            res_draw = client.post('/api/draw', json={'room_id': room_id, 'source': 'closed'})
            draw_data = res_draw.get_json() or {}
            drawn_card = draw_data.get('card')
            results.append(f"[{'OK' if res_draw.status_code == 200 and drawn_card else 'FAIL'}] POST /api/draw -> HTTP {res_draw.status_code} (card={drawn_card})")

            # 3. Test /api/discard
            if drawn_card:
                res_disc = client.post('/api/discard', json={'room_id': room_id, 'card_id': drawn_card['id']})
                results.append(f"[{'OK' if res_disc.status_code == 200 else 'FAIL'}] POST /api/discard -> HTTP {res_disc.status_code}")

            # 4. Test /api/drop
            res_drop = client.post('/api/drop', json={'room_id': room_id})
            drop_data = res_drop.get_json() or {}
            results.append(f"[{'OK' if res_drop.status_code == 200 else 'FAIL'}] POST /api/drop -> HTTP {res_drop.status_code} ({drop_data.get('message')})")

            # 5. Test /api/declare
            res_decl = client.post('/api/declare', json={'room_id': room_id, 'is_valid': False, 'deadwood': 45})
            decl_data = res_decl.get_json() or {}
            results.append(f"[{'OK' if res_decl.status_code == 200 else 'FAIL'}] POST /api/declare -> HTTP {res_decl.status_code} ({decl_data.get('message')})")

    output = "\n".join(results)
    return render_template('return.html', output=output)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
