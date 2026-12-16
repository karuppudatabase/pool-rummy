import os
import random
import logging
from collections import deque

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
server_logs = deque(maxlen=200)


class MemoryLogHandler(logging.Handler):
    def emit(self, record):
        server_logs.append(self.format(record))


logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s: %(message)s')
logger = logging.getLogger("pool_rummy")
mem_handler = MemoryLogHandler()
mem_handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s'))
logger.addHandler(mem_handler)

SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
BOT_NAMES = ['Aynal Hoque', 'Tanya Ashish', 'BusSsineS MEn', 'Vikram_99', 'Priya_R']

rooms = {}


def find_file(filename):
    for root, dirs, files in os.walk(BASE_DIR):
        if '.venv' in root or '.git' in root:
            continue
        if filename in files:
            return os.path.join(root, filename)
    return None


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
