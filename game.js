window.onerror = function(message, source, lineno) {
  fetch('/api/client-log', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ msg: 'JS Error (Line ' + lineno + '): ' + message })
  });
};

const username = "USER_" + Math.floor(10000 + Math.random() * 90000);
document.getElementById('player-name').innerText = username;

const RANK_ORDER = {'A':1,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':11,'Q':12,'K':13,'PJ':99};
const PTS_MAP = {'A':10,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':10,'Q':10,'K':10,'PJ':0};

let walletBalance = 10.00;
let currentRoom = null;
let currentPoolLimit = 101;
let wildRank = '';
let cardGroups = [];
let selectedCardIds = new Set();
let draggedCardId = null;

let turnSeconds = 58;
let timerInterval = null;

function startTurnTimer() {
  clearInterval(timerInterval);
  turnSeconds = 58;
  updateTimerUI();
  timerInterval = setInterval(async () => {
    turnSeconds--;
    updateTimerUI();
    if (turnSeconds <= 0) {
      clearInterval(timerInterval);
      await handleTurnTimeout();
    }
  }, 1000);
}

function updateTimerUI() {
  const pill = document.getElementById('turn-timer');
  if (!pill) return;
  pill.innerText = turnSeconds + 's';
  pill.style.background = turnSeconds <= 10 ? '#ef4444' : '#f59e0b';
  pill.style.color = turnSeconds <= 10 ? '#fff' : '#000';
}

async function handleTurnTimeout() {
  if (!currentRoom) return;
  if (totalCardsInHand() === 13) {
    const drawRes = await apiCall('/api/draw', { room_id: currentRoom, source: 'closed' });
    if (drawRes && drawRes.card) {
      cardGroups.at(-1).push(drawRes.card);
    }
  }
  if (totalCardsInHand() === 14) {
    const lastGroup = cardGroups.at(-1);
    const autoCard = lastGroup.at(-1);
    selectedCardIds.clear();
    selectedCardIds.add(autoCard.id);
    await discardSelected(true);
  }
}

function showScreen(id) {
  if (id !== 'game-screen') clearInterval(timerInterval);
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  document.getElementById(id).classList.add('active');
}

function totalCardsInHand() {
  return cardGroups.reduce((sum, g) => sum + g.length, 0);
}

function updateSelectionButton() {
  const btn = document.getElementById('group-selected-btn');
  if (btn) btn.innerText = 'Group Selected (' + selectedCardIds.size + ')';
}

function updateDropButton(turnsPlayed) {
  const btn = document.getElementById('drop-btn');
  if (!btn) return;
  const firstPts = currentPoolLimit === 101 ? 20 : 40;
  const midPts = currentPoolLimit === 101 ? 40 : 80;
  btn.innerText = turnsPlayed === 0 ? 'Drop (' + firstPts + ')' : 'Middle Drop (' + midPts + ')';
}

function initDefaultGroups(cards) {
  cardGroups = [
    cards.slice(0, 3),
    cards.slice(3, 7),
    cards.slice(7, 10),
    cards.slice(10, 13)
  ].filter(g => g.length > 0);
}

function renderPlayersBar(players) {
  document.getElementById('opponents-bar').innerHTML = players
    .map(p => `<div class="seat-badge ${p.eliminated ? 'out' : ''}">${p.name}${p.is_bot ? ' 🤖' : ' (You)'} | PTS: ${p.pts}/${currentPoolLimit}</div>`)
    .join('');
}

async function apiCall(endpoint, payload) {
  try {
    const res = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const rawText = await res.text();
    let data = null;
    try {
      data = JSON.parse(rawText);
    } catch (parseErr) {
      alert('Server returned non-JSON (' + res.status + '). Tap Back and start a new table.');
      return null;
    }
    if (!res.ok || data.error) {
      alert(data.error || 'Server error (' + res.status + ')');
      return null;
    }
    return data;
  } catch (networkErr) {
    alert('Network error: ' + networkErr.message);
    return null;
  }
}

async function startPractice(maxPlayers = 2) {
  currentPoolLimit = 101;
  showScreen('game-screen');
  document.getElementById('room-title').innerText = `Practice (${maxPlayers}P Free)`;
  document.getElementById('turn-indicator').innerText = 'Dealing practice cards...';

  const data = await apiCall('/api/join', {
    pool_type: 101,
    max_players: maxPlayers,
    prize: 0,
    username: username
  });
  if (!data) return;

  currentRoom = data.room_id;
  wildRank = data.wild_joker.rank;
  selectedCardIds.clear();
  updateSelectionButton();
  updateDropButton(0);
  initDefaultGroups(data.hand);

  renderPlayersBar(data.players);
  renderCardBox('wild-slot', data.wild_joker);
  renderCardBox('open-slot', data.open_top);
  document.getElementById('turn-indicator').innerText = 'PRACTICE TURN: Draw from Closed or Open Deck';
  renderHand();
  startTurnTimer();
}

async function joinGame(poolType, maxPlayers, prize) {
  currentPoolLimit = poolType;
  walletBalance = Math.max(0, +(walletBalance - 0.5).toFixed(2));
  const balEl = document.getElementById('wallet-bal');
  if (balEl) balEl.innerText = '₹' + walletBalance.toFixed(2);

  showScreen('game-screen');
  document.getElementById('room-title').innerText = `${poolType} Pool (${maxPlayers}P)`;
  document.getElementById('turn-indicator').innerText = 'Dealing cards...';

  const data = await apiCall('/api/join', { pool_type: poolType, max_players: maxPlayers, prize: prize, username: username });
  if (!data) return;

  currentRoom = data.room_id;
  wildRank = data.wild_joker.rank;
  selectedCardIds.clear();
  updateSelectionButton();
  updateDropButton(0);
  initDefaultGroups(data.hand);

  renderPlayersBar(data.players);
  renderCardBox('wild-slot', data.wild_joker);
  renderCardBox('open-slot', data.open_top);
  document.getElementById('turn-indicator').innerText = 'YOUR TURN: Draw from Closed or Open Deck';
  renderHand();
  startTurnTimer();
}

function renderCardBox(elementId, card) {
  const box = document.getElementById(elementId);
  if (!card) { box.innerHTML = '-'; return; }
  const isRed = card.suit === '♥' || card.suit === '♦';
  const suitTxt = card.suit === 'JOKER' ? '🃏' : card.suit;
  box.innerHTML = `<div class="card ${isRed ? 'red' : ''}"><span>${card.rank}</span><span>${suitTxt}</span></div>`;
}

function evaluateGroup(cards) {
  const nonJokers = cards.filter(c => c.suit !== 'JOKER' && c.rank !== wildRank);
  const jokersCount = cards.length - nonJokers.length;

  if (cards.length < 3) {
    const pts = nonJokers.reduce((s, c) => s + PTS_MAP[c.rank], 0);
    return { label: `Invalid(${pts})`, valid: false, type: 'invalid', pts };
  }

  if (jokersCount === 0) {
    const firstSuit = nonJokers[0].suit;
    const sameSuit = nonJokers.every(c => c.suit === firstSuit);
    if (sameSuit && isConsecutive(nonJokers, 0)) {
      return { label: 'Pure Sequence', valid: true, type: 'pure', pts: 0 };
    }
  }

  if (nonJokers.length > 0) {
    const firstCard = nonJokers[0];
    const sameSuit = nonJokers.every(c => c.suit === firstCard.suit);
    if (sameSuit && isConsecutive(nonJokers, jokersCount)) {
      return { label: 'Sequence', valid: true, type: 'seq', pts: 0 };
    }

    const sameRank = nonJokers.every(c => c.rank === firstCard.rank);
    const uniqueSuits = new Set(nonJokers.map(c => c.suit)).size === nonJokers.length;
    if (cards.length <= 4 && sameRank && uniqueSuits) {
      return { label: 'Set', valid: true, type: 'set', pts: 0 };
    }
  }

  const pts = nonJokers.reduce((s, c) => s + PTS_MAP[c.rank], 0);
  return { label: `Invalid(${pts})`, valid: false, type: 'invalid', pts };
}

function isConsecutive(nonJokers, jokersAvailable) {
  const ranksLowAce = nonJokers.map(c => RANK_ORDER[c.rank]).sort((a, b) => a - b);
  const ranksHighAce = nonJokers.map(c => c.rank === 'A' ? 14 : RANK_ORDER[c.rank]).sort((a, b) => a - b);
  return checkGaps(ranksLowAce, jokersAvailable) || checkGaps(ranksHighAce, jokersAvailable);
}

function checkGaps(sortedNums, jokersAvailable) {
  let gaps = 0;
  for (let i = 1; i < sortedNums.length; i++) {
    const diff = sortedNums[i] - sortedNums[i - 1];
    if (diff === 0) return false;
    gaps += (diff - 1);
  }
  return gaps <= jokersAvailable;
}

function renderHand() {
  const container = document.getElementById('hand-container');
  container.innerHTML = '';

  cardGroups.forEach((group, gIdx) => {
    if (group.length === 0) return;
    const evalRes = evaluateGroup(group);

    const groupDiv = document.createElement('div');
    groupDiv.className = 'card-group' + (selectedCardIds.size > 0 ? ' drop-target' : '');

    groupDiv.ondragover = (e) => e.preventDefault();
    groupDiv.ondrop = (e) => {
      e.preventDefault();
      if (draggedCardId) {
        selectedCardIds.add(draggedCardId);
        moveSelectedToGroup(gIdx);
        draggedCardId = null;
      }
    };

    const cardsRow = document.createElement('div');
    cardsRow.className = 'group-cards';

    group.forEach(card => {
      const isRed = card.suit === '♥' || card.suit === '♦';
      const isWild = card.suit === 'JOKER' || card.rank === wildRank;
      const isSelected = selectedCardIds.has(card.id);
      const suitTxt = card.suit === 'JOKER' ? '🃏' : card.suit;
      const el = document.createElement('div');
      el.className = 'card ' + (isRed ? 'red' : '') + ' ' + (isSelected ? 'selected' : '');
      el.draggable = true;
      el.ondragstart = () => { draggedCardId = card.id; };
      el.innerHTML = '<span>' + card.rank + '</span><span>' + suitTxt + '</span>' + (isWild ? '<span class="joker-badge">J</span>' : '');

      el.onclick = () => {
        if (selectedCardIds.has(card.id)) {
          selectedCardIds.delete(card.id);
        } else {
          selectedCardIds.add(card.id);
        }
        updateSelectionButton();
        renderHand();
      };
      cardsRow.appendChild(el);
    });

    const labelDiv = document.createElement('div');
    labelDiv.className = 'group-label ' + (evalRes.valid ? 'lbl-valid' : 'lbl-invalid');


   labelDiv.innerText = selectedCardIds.size > 0 ? evalRes.label + ' (Move Here)' : evalRes.label;
labelDiv.onclick = () => moveSelectedToGroup(gIdx);
groupDiv.appendChild(cardsRow);
groupDiv.appendChild(labelDiv);
container.appendChild(groupDiv);
});
}
function groupSelectedCards() {
if (selectedCardIds.size === 0) {
return alert('Tap 3 or 4 cards in your hand first, then tap "Group Selected"!');
}
const extracted = [];
cardGroups = cardGroups.map(g => {
const keep = [];
g.forEach(c => {
if (selectedCardIds.has(c.id)) extracted.push(c);
else keep.push(c);
});
return keep;
}).filter(g => g.length > 0);
if (extracted.length > 0) {
extracted.sort((a, b) => RANK_ORDER[a.rank] - RANK_ORDER[b.rank]);
cardGroups.unshift(extracted);
}
selectedCardIds.clear();
updateSelectionButton();
renderHand();
}
function moveSelectedToNextSet() {
if (selectedCardIds.size === 0) {
return alert('Tap 1 or more cards first, then tap "Move Next →" to shift them into the next set!');
}
  let currentGroupIdx = 0;
for (let i = 0; i < cardGroups.length; i++) {
if (cardGroups.at(i).some(c => selectedCardIds.has(c.id))) {
currentGroupIdx = i;
break;
}
}
const extracted = [];
cardGroups = cardGroups.map(g => {
const keep = [];
g.forEach(c => {
if (selectedCardIds.has(c.id)) extracted.push(c);
else keep.push(c);
});
return keep;
});
if (cardGroups.length <= 1) {
cardGroups = cardGroups.filter(g => g.length > 0);
cardGroups.push(extracted);
} else {
const nextIdx = (currentGroupIdx + 1) % cardGroups.length;
extracted.forEach(c => cardGroups.at(nextIdx).push(c));
cardGroups = cardGroups.filter(g => g.length > 0);
}
updateSelectionButton();
renderHand();
}
function moveSelectedToGroup(targetGroupIdx) {
if (selectedCardIds.size === 0) return;
const targetGroupRef = cardGroups.at(targetGroupIdx);
const extracted = [];
  cardGroups = cardGroups.map(g => {
if (g === targetGroupRef) return g;
const keep = [];
g.forEach(c => {
if (selectedCardIds.has(c.id)) extracted.push(c);
else keep.push(c);
});
return keep;
});
extracted.forEach(c => targetGroupRef.push(c));
cardGroups = cardGroups.filter(g => g.length > 0);
selectedCardIds.clear();
updateSelectionButton();
renderHand();
}
function autoGroupHand() {
const allCards = cardGroups.flat();
const bySuit = { '♠': [], '♥': [], '♣': [], '♦': [], 'JOKER': [] };
allCards.forEach(c => bySuit[c.suit].push(c));
Object.values(bySuit).forEach(arr => arr.sort((a, b) => RANK_ORDER[a.rank] - RANK_ORDER[b.rank]));
cardGroups = Object.values(bySuit).filter(g => g.length > 0);
selectedCardIds.clear();
updateSelectionButton();
renderHand();
}
async function drawCard(source) {
if (totalCardsInHand() !== 13) return alert('Already drew a card! Select 1 card and tap Discard or Declare.');
const data = await apiCall('/api/draw', { room_id: currentRoom, source });
if (!data) return;
cardGroups.at(-1).push(data.card);
renderCardBox('open-slot', data.open_top);
updateDropButton(data.turns_played);
document.getElementById('turn-indicator').innerText = 'Select 1 card → Tap Discard or Declare';
renderHand();
}
async function discardSelected(isAuto = false) {
if (totalCardsInHand() !== 14) return alert('Draw a card from Closed or Open Deck first!');
if (selectedCardIds.size !== 1) return alert('Select exactly 1 card to discard!');
const cardIdToDiscard = Array.from(selectedCardIds).at(0);
const data = await apiCall('/api/discard', { room_id: currentRoom, card_id: cardIdToDiscard });
if (!data) return;
cardGroups = cardGroups.map(g => g.filter(c => c.id !== cardIdToDiscard)).filter(g => g.length > 0);
selectedCardIds.clear();
updateSelectionButton();
renderCardBox('open-slot', data.open_top);
document.getElementById('turn-indicator').innerText = (isAuto ? 'Time up! Auto-discarded | ' : '') + ${data.last_bot_action} → YOUR TURN;
renderHand();
startTurnTimer();
}
async function dropRound() {
if (!confirm('Are you sure you want to drop this deal?')) return;
const data = await apiCall('/api/drop', { room_id: currentRoom });
if (!data) return;
handleRoundEnd(data);
}
async function declareShow() {
if (totalCardsInHand() !== 14) {
return alert('Draw a card first (14 cards), select your 14th finish card, and then tap Declare!');
}
if (selectedCardIds.size !== 1) {
return alert('Select the 1 single 14th card you want to drop into the Finish Slot before tapping Declare!');
}
const finishCardId = Array.from(selectedCardIds).at(0);
const remainingGroups = cardGroups
.map(g => g.filter(c => c.id !== finishCardId))
.filter(g => g.length > 0);
const evaluations = remainingGroups.map(g => evaluateGroup(g));
const hasPureSeq = evaluations.some(e => e.type === 'pure');
const seqCount = evaluations.filter(e => e.type === 'pure' || e.type === 'seq').length;
const allValid = evaluations.every(e => e.valid);
const isValidShow = hasPureSeq && seqCount >= 2 && allValid;
const deadwood = evaluations.reduce((sum, e) => sum + e.pts, 0);
if (!isValidShow) {
let reason = 'You have a Wrong Show!\n\n';
if (!hasPureSeq) reason += '• Missing at least 1 Pure Sequence (no Jokers).\n';
else if (seqCount < 2) reason += '• Need at least 2 Sequences total.\n';
if (!allValid) reason += '• Invalid cards remaining (' + deadwood + ' deadwood PTS).\n';
reason += '\nDeclaring now will add +80 penalty PTS. Continue?';
if (!confirm(reason)) return;
}

function handleRoundEnd(data) {
selectedCardIds.clear();
updateSelectionButton();
renderPlayersBar(data.players);
if (data.match_over) {
clearInterval(timerInterval);
if (data.winner === username && data.prize > 0) {
walletBalance = +(walletBalance + data.prize).toFixed(2);
const balEl = document.getElementById('wallet-bal');
if (balEl) balEl.innerText = '₹' + walletBalance.toFixed(2);
}
const winText = document.getElementById('winner-text');
const prizeText = document.getElementById('prize-text');
const standings = document.getElementById('final-standings');
const modal = document.getElementById('winner-modal');
if (winText) winText.innerText = Winner: ${data.winner};
if (prizeText) prizeText.innerText = data.prize > 0 ? Prize Won: ₹${data.prize.toFixed(2)} : 'Practice Match Completed';
if (standings) {
standings.innerHTML = data.players
.map(p => <div style="padding:4px 0;">${p.name}: <strong>${p.pts} PTS</strong> ${p.eliminated ? '(Eliminated)' : '(Winner)'}</div>)
.join('');
}
if (modal) modal.style.display = 'flex';
return;
}
  alert(data.message);
wildRank = data.wild_joker.rank;
updateDropButton(0);
initDefaultGroups(data.hand);
renderCardBox('wild-slot', data.wild_joker);
renderCardBox('open-slot', data.open_top);
document.getElementById('turn-indicator').innerText = 'New Round Started! YOUR TURN';
renderHand();
startTurnTimer();
}
function closeWinnerModal() {
const modal = document.getElementById('winner-modal');
if (modal) modal.style.display = 'none';
currentRoom = null;
showScreen('lobby-screen');
}
  
