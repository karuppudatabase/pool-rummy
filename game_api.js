window.onerror = function(message, source, lineno) {
  fetch('/api/client-log', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ msg: 'JS Error (Line ' + lineno + '): ' + message })
  });
};

const savedUser = localStorage.getItem('rummy_user') || ("USER_" + Math.floor(10000 + Math.random() * 90000));
localStorage.setItem('rummy_user', savedUser);
const username = savedUser;
document.getElementById('player-name').innerText = username;

let walletBalance = 10.00;
let currentRoom = null;
let currentPoolLimit = 101;
let wildRank = '';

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

async function syncWallet(addCash = 0) {
  const data = await apiCall('/api/wallet', { username, add_cash: addCash });
  if (data && typeof data.balance === 'number') {
    walletBalance = data.balance;
    const balEl = document.getElementById('wallet-bal');
    if (balEl) balEl.innerText = '₹' + walletBalance.toFixed(2);
  }
}

async function handleTurnTimeout() {
  if (!currentRoom) return;
  if (totalCardsInHand() === 13) {
    const drawRes = await apiCall('/api/draw', { room_id: currentRoom, source: 'closed' });
    if (drawRes && drawRes.card) cardGroups.at(-1).push(drawRes.card);
  }
  if (totalCardsInHand() === 14) {
    const lastGroup = cardGroups.at(-1);
    const autoCard = lastGroup.at(-1);
    selectedCardIds.clear();
    selectedCardIds.add(autoCard.id);
    await discardSelected(true);
  }
}

async function startPractice(maxPlayers = 2) {
  currentPoolLimit = 101;
  showScreen('game-screen');
  document.getElementById('room-title').innerText = `Practice (${maxPlayers}P Free)`;
  document.getElementById('turn-indicator').innerText = 'Dealing practice cards...';

  const data = await apiCall('/api/join', { pool_type: 101, max_players: maxPlayers, prize: 0, username });
  if (!data) return;
  setupTableFromJoin(data, 'PRACTICE TURN: Draw from Closed or Open Deck');
}

async function joinGame(poolType, maxPlayers, prize) {
  currentPoolLimit = poolType;
  showScreen('game-screen');
  document.getElementById('room-title').innerText = `${poolType} Pool (${maxPlayers}P)`;
  document.getElementById('turn-indicator').innerText = 'Dealing cards...';

  const data = await apiCall('/api/join', { pool_type: poolType, max_players: maxPlayers, prize, entry_fee: 0.5, username });
  if (!data) return;
  await syncWallet(0);
  setupTableFromJoin(data, 'YOUR TURN: Draw from Closed or Open Deck');
}

function setupTableFromJoin(data, statusMsg) {
  currentRoom = data.room_id;
  wildRank = data.wild_joker.rank;
  selectedCardIds.clear();
  updateSelectionButton();
  updateDropButton(0);
  initDefaultGroups(data.hand);
  renderPlayersBar(data.players);
  renderCardBox('wild-slot', data.wild_joker);
  renderCardBox('open-slot', data.open_top);
  document.getElementById('turn-indicator').innerText = statusMsg;
  renderHand();
  startTurnTimer();
}

async function drawCard(source) {
  if (totalCardsInHand() !== 13) return alert('Already drew a card! Select 1 card and tap Discard or Declare.');
  const data = await apiCall('/api/draw', { room_id: currentRoom, source });
  if (!data) return;
  playSound('card');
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
  if (data.bot_declared) return handleRoundEnd(data);

  playSound('card');
  cardGroups = cardGroups.map(g => g.filter(c => c.id !== cardIdToDiscard)).filter(g => g.length > 0);
  selectedCardIds.clear();
  updateSelectionButton();
  renderCardBox('open-slot', data.open_top);
  document.getElementById('turn-indicator').innerText = (isAuto ? 'Time up! Auto-discarded | ' : '') + `${data.last_bot_action} → YOUR TURN`;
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
  if (totalCardsInHand() !== 14) return alert('Draw a card first (14 cards), select your 14th finish card, and then tap Declare!');
  if (selectedCardIds.size !== 1) return alert('Select the 1 single 14th card you want to drop into the Finish Slot before tapping Declare!');

  const finishCardId = Array.from(selectedCardIds).at(0);
  const remainingGroups = cardGroups.map(g => g.filter(c => c.id !== finishCardId)).filter(g => g.length > 0);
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

  const data = await apiCall('/api/declare', { room_id: currentRoom, is_valid: isValidShow, deadwood });
  if (!data) return;
  handleRoundEnd(data);
}

async function handleRoundEnd(data) {
  selectedCardIds.clear();
  updateSelectionButton();
  renderPlayersBar(data.players);

  if (data.match_over) {
    clearInterval(timerInterval);
    playSound('win');
    await syncWallet(0);
    const winText = document.getElementById('winner-text');
    const prizeText = document.getElementById('prize-text');
    const standings = document.getElementById('final-standings');
    const modal = document.getElementById('winner-modal');

    if (winText) winText.innerText = `Winner: ${data.winner}`;
    if (prizeText) prizeText.innerText = data.prize > 0 ? `Prize Won: ₹${data.prize.toFixed(2)}` : 'Practice Match Completed';
    if (standings) {
      standings.innerHTML = data.players
        .map(p => `<div style="padding:4px 0;">${p.name}: <strong>${p.pts} PTS</strong> ${p.eliminated ? '(Eliminated)' : '(Winner)'}</div>`)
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

syncWallet(0);
