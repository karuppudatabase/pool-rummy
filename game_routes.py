import random
from flask import Blueprint, request, jsonify
from game_engine import (
    BOT_NAMES, rooms, logger,
    deal_new_round, check_match_winner
)

game_bp = Blueprint('game_bp', __name__)


@game_bp.route('/api/join', methods=['POST'])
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


@game_bp.route('/api/draw', methods=['POST'])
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
    logger.info(f"[{data.get('room_id')}] {user['name']} drew {card['rank']}{card['suit']} from {source}")
    return jsonify({
        'card': card,
        'open_top': room['open_deck'][-1] if room['open_deck'] else None,
        'turns_played': room['turns_played']
    })


@game_bp.route('/api/discard', methods=['POST'])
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
    logger.info(f"[{data.get('room_id')}] {user['name']} discarded {discarded['rank']}{discarded['suit']}")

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


@game_bp.route('/api/drop', methods=['POST'])
def api_drop():
    data = request.json or {}
    room = rooms.get(data.get('room_id'))
    if not room:
        return jsonify({'error': 'Room expired. Tap Back and rejoin.'}), 404

    pool_limit = room['pool_limit']
    is_first_drop = (room['turns_played'] == 0)
    penalty = (20 if is_first_drop else 40) if pool_limit == 101 else (40 if is_first_drop else 80)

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

    logger.info(f"[{data.get('room_id')}] {user['name']} {drop_label} (+{penalty} PTS)")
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


@game_bp.route('/api/declare', methods=['POST'])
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

    logger.info(f"[{data.get('room_id')}] Declare: {message}")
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
