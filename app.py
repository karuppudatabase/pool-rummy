import os
import random
import eventlet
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
    room_id = f"{data['pool_type']}_{data['max_players']}_{request.sid[:5]}"
    username = data.get('username', f"USER_{random.randint(10000,99999)}")
    join_room(room_id)

    rooms[room_id] = {
        'pool_limit': int(data['pool_type']),
        'max_players': int(data['max_players']),
        'players': [{
            'sid': request.sid,
            'name': username,
            'hand': [],
            'pts': 0,
            'is_bot': False
        }],
        'deck': [],
        'open_deck': [],
        'wild_joker': None,
        'turn_index': 0,
        'started': False
    }

    emit('room_update', {
        'room_id': room_id,
        'players': [{'name': p['name'], 'pts': p['pts']} for p in rooms[room_id]['players']],
        'max_players': rooms[room_id]['max_players']
    }, room=room_id)

    # Auto-fill remaining seats with AI bots after 3 seconds
    socketio.start_background_task(fill_bots_and_start, room_id)

def fill_bots_and_start(room_id):
    eventlet.sleep(3)
    room = rooms.get(room_id)
    if not room or room['started']:
        return

    used_names = {p['name'] for p in room['players']}
    available_names = [n for n in BOT_NAMES if n not in used_names]
    random.shuffle(available_names)

    while len(room['players']) < room['max_players']:
        bot_name = available_names.pop() if available_names else f"BOT_{random.randint(100,999)}"
        room['players'].append({
            'sid': f"bot_{random.randint(10000,99999)}",
            'name': bot_name,
            'hand': [],
            'pts': 0,
            'is_bot': True
        })

    socketio.emit('room_update', {
        'room_id': room_id,
        'players': [{'name': p['name'], 'pts': p['pts']} for p in room['players']],
        'max_players': room['max_players']
    }, room=room_id)

    start_deal(room_id)

def start_deal(room_id):
    room = rooms[room_id]
    room['started'] = True
    deck = create_deck(1 if room['max_players'] == 2 else 2)
    room['wild_joker'] = deck.pop()
    room['open_deck'] = [deck.pop()]
    room['deck'] = deck
    room['turn_index'] = 0

    for p in room['players']:
        p['hand'] = [room['deck'].pop() for _ in range(13)]
        if not p['is_bot']:
            socketio.emit('deal_cards', {
                'hand': p['hand'],
                'wild_joker': room['wild_joker'],
                'open_top': room['open_deck'][-1],
                'active_player': room['players'][room['turn_index']]['name']
            }, room=p['sid'])

    if room['players'][room['turn_index']]['is_bot']:
        socketio.start_background_task(bot_take_turn, room_id)

def bot_take_turn(room_id):
    eventlet.sleep(2)
    room = rooms.get(room_id)
    if not room:
        return
    bot = room['players'][room['turn_index']]
    if not bot['is_bot']:
        return

    # Refill closed deck if empty
    if not room['deck'] and len(room['open_deck']) > 1:
        top = room['open_deck'].pop()
        room['deck'] = room['open_deck']
        random.shuffle(room['deck'])
        room['open_deck'] = [top]

    # Bot draws from closed deck
    if room['deck']:
        bot['hand'].append(room['deck'].pop())

    eventlet.sleep(1.5)

    # Bot discards a non-joker card
    wild_rank = room['wild_joker']['rank']
    non_jokers = [c for c in bot['hand'] if c['rank'] != wild_rank and c['suit'] != 'JOKER']
    discard = random.choice(non_jokers if non_jokers else bot['hand'])
    bot['hand'].remove(discard)
    room['open_deck'].append(discard)

    room['turn_index'] = (room['turn_index'] + 1) % len(room['players'])
    next_player = room['players'][room['turn_index']]

    socketio.emit('turn_changed', {
        'open_top': discard,
        'active_player': next_player['name']
    }, room=room_id)

    if next_player['is_bot']:
        socketio.start_background_task(bot_take_turn, room_id)

@socketio.on('draw_closed')
def handle_draw_closed(data):
    room = rooms.get(data['room_id'])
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
    room = rooms.get(data['room_id'])
    if not room or not room['open_deck']:
        return
    player = room['players'][room['turn_index']]
    if player['sid'] != request.sid or len(player['hand']) != 13:
        return
    card = room['open_deck'].pop()
    player['hand'].append(card)
    emit('card_drawn', {'card': card, 'source': 'open'})
    emit('open_deck_updated', {'open_top': room['open_deck'][-1] if room['open_deck'] else None}, room=data['room_id'])

@socketio.on('discard_card')
def handle_discard(data):
    room_id = data['room_id']
    room = rooms.get(room_id)
    if not room:
        return
    player = room['players'][room['turn_index']]
    if player['sid'] != request.sid or len(player['hand']) != 14:
        return

    card_id = data['card_id']
    discarded = next((c for c in player['hand'] if c['id'] == card_id), None)
    if not discarded:
        return

    player['hand'].remove(discarded)
    room['open_deck'].append(discarded)
    room['turn_index'] = (room['turn_index'] + 1) % len(room['players'])
    next_player = room['players'][room['turn_index']]

    emit('turn_changed', {
        'open_top': discarded,
        'active_player': next_player['name']
    }, room=room_id)

    if next_player['is_bot']:
        socketio.start_background_task(bot_take_turn, room_id)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    socketio.run(app, host='0.0.0.0', port=port)
