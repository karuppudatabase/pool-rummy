import os
import random
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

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

@app.route('/')
def index():
    return render_template('index.html')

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
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room not found'}), 404

    user = room['players'][0]
    if len(user['hand']) != 13:
        return jsonify({'error': 'Already drawn'}), 400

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
    return jsonify({
        'card': card,
        'open_top': room['open_deck'][-1] if room['open_deck'] else None
    })

@app.route('/api/discard', methods=['POST'])
def api_discard():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room not found'}), 404

    user = room['players'][0]
    if len(user['hand']) != 14:
        return jsonify({'error': 'Draw first'}), 400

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

@app.route('/api/declare', methods=['POST'])
def api_declare():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room not found'}), 404

    is_valid_show = bool(data.get('is_valid', False))
    user_deadwood = min(int(data.get('deadwood', 80)), 80)
    pool_limit = room['pool_limit']

    if is_valid_show:
        # Valid show: user gets 0 pts; active bots get random realistic penalty points (15-65)
        for bot in room['players'][1:]:
            if not bot.get('eliminated'):
                bot['pts'] += random.randint(15, 65)
                if bot['pts'] >= pool_limit:
                    bot['eliminated'] = True
        message = "VALID SHOW! You scored 0 PTS."
    else:
        # Invalid declaration penalty: 80 points in Indian Pool Rummy
        penalty = 80
        room['players'][0]['pts'] += penalty
        if room['players'][0]['pts'] >= pool_limit:
            room['players'][0]['eliminated'] = True
        message = f"INVALID SHOW! +{penalty} penalty points added."

    # Deal next round automatically
    deal_new_round(room)

    return jsonify({
        'message': message,
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot'], 'eliminated': p['eliminated']} for p in room['players']],
        'hand': room['players'][0]['hand'],
        'wild_joker': room['wild_joker'],
        'open_top': room['open_deck'][-1]
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
