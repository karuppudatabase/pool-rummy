import eventlet
eventlet.monkey_patch()

import os
import random
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'pool-rummy-secret')
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="eventlet")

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

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('join_table')
def handle_join(data):
    pool_type = int(data.get('pool_type', 101))
    max_players = int(data.get('max_players', 2))
    room_id = f"{pool_type}_{max_players}_{request.sid[:6]}"
    username = data.get('username', f"USER_{random.randint(10000,99999)}")
    join_room(room_id)

    players = [{
        'sid': request.sid,
        'name': username,
        'hand': [],
        'pts': 0,
        'is_bot': False
    }]

    # Immediately assign AI bot agents to fill remaining seats
    bot_pool = BOT_NAMES[:]
    random.shuffle(bot_pool)
    while len(players) < max_players:
        bname = bot_pool.pop() if bot_pool else f"BOT_{random.randint(100,999)}"
        players.append({
            'sid': f"bot_{random.randint(10000,99999)}",
            'name': bname,
            'hand': [],
            'pts': 0,
            'is_bot': True
        })

    deck = create_deck(1 if max_players == 2 else 2)
    wild_joker = deck.pop()
    while wild_joker['suit'] == 'JOKER':
        deck.insert(0, wild_joker)
        wild_joker = deck.pop()
    open_top = deck.pop()

    for p in players:
        p['hand'] = [deck.pop() for _ in range(13)]

    rooms[room_id] = {
        'pool_limit': pool_type,
        'max_players': max_players,
        'players': players,
        'deck': deck,
        'open_deck': [open_top],
        'wild_joker': wild_joker,
        'turn_index': 0
    }

    emit('room_update', {
        'room_id': room_id,
        'players': [{'name': p['name'], 'pts': p['pts'], 'is_bot': p['is_bot']} for p in players],
        'max_players': max_players
    })

    emit('deal_cards', {
        'room_id': room_id,
        'hand': players[0]['hand'],
        'wild_joker': wild_joker,
        'open_top': open_top,
        'active_player': players[0]['name']
    })

def run_bot_turns(room_id):
    room = rooms.get(room_id)
    if not room:
        return

    while room['players'][room['turn_index']]['is_bot']:
        eventlet.sleep(1.5)
        bot = room['players'][room['turn_index']]

        if not room['deck'] and len(room['open_deck']) > 1:
            top = room['open_deck'].pop()
            room['deck'] = room['open_deck']
            random.shuffle(room['deck'])
            room['open_deck'] = [top]

        if room['deck']:
            bot['hand'].append(room['deck'].pop())

        wild_rank = room['wild_joker']['rank']
        non_jokers = [c for c in bot['hand'] if c['rank'] != wild_rank and c['suit'] != 'JOKER']
        discard = random.choice(non_jokers if non_jokers else bot['hand'])
        bot['hand'].remove(discard)
        room['open_deck'].append(discard)

        room['turn_index'] = (room['turn_index'] + 1) % len(room['players'])
        next_player = room['players'][room['turn_index']]

        socketio.emit('turn_changed', {
            'open_top': discard,
            'active_player': next_player['name'],
            'bot_action': f"{bot['name']} discarded {discard['rank']}{discard['suit']}"
        }, room=room_id)

@socketio.on('draw_closed')
def handle_draw_closed(data):
    room = rooms.get(data.get('room_id'))
    if not room or not room['deck']:
        return
    player = room['players'][room['turn_index']]
    if player['sid'] != request.sid or len(player['hand']) != 13:
        return
    card = room['deck'].pop()
    player['hand'].append(card)
    emit('card_drawn', {'card': card, 'source': 'closed'})

@socketio.on('draw_open')
def handle_draw_open(data):
    room = rooms.get(data.get('room_id'))
    if not room or not room['open_deck']:
        return
    player = room['players'][room['turn_index']]
    if player['sid'] != request.sid or len(player['hand']) != 13:
        return
    card = room['open_deck'].pop()
    player['hand'].append(card)
    emit('card_drawn', {'card': card, 'source': 'open'})
    emit('open_deck_updated', {'open_top': room['open_deck'][-1] if room['open_deck'] else None})

@socketio.on('discard_card')
def handle_discard(data):
    room_id = data.get('room_id')
    room = rooms.get(room_id)
    if not room:
        return
    player = room['players'][room['turn_index']]
    if player['sid'] != request.sid or len(player['hand']) != 14:
        return

    card_id = data.get('card_id')
    discarded = next((c for c in player['hand'] if c['id'] == card_id), None)
    if not discarded:
        return

    player['hand'].remove(discarded)
    room['open_deck'].append(discarded)
    room['turn_index'] = (room['turn_index'] + 1) % len(room['players'])
    next_player = room['players'][room['turn_index']]

    emit('turn_changed', {
        'open_top': discarded,
        'active_player': next_player['name'],
        'bot_action': ''
    })

    if next_player['is_bot']:
        socketio.start_background_task(run_bot_turns, room_id)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    socketio.run(app, host='0.0.0.0', port=port)
