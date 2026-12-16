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
  if (turnSeconds <= 10 && turnSeconds > 0) playSound('warn');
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

function renderCardBox(elementId, card) {
  const box = document.getElementById(elementId);
  if (!card) { box.innerHTML = '-'; return; }
  const isRed = card.suit === '♥' || card.suit === '♦';
  const suitTxt = card.suit === 'JOKER' ? '🃏' : card.suit;
  box.innerHTML = `<div class="card ${isRed ? 'red' : ''}"><span>${card.rank}</span><span>${suitTxt}</span></div>`;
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
        playSound('card');
        if (selectedCardIds.has(card.id)) selectedCardIds.delete(card.id);
        else selectedCardIds.add(card.id);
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
  if (selectedCardIds.size === 0) return alert('Tap 3 or 4 cards first, then tap "Group Selected"!');
  playSound('card');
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
  if (selectedCardIds.size === 0) return alert('Tap 1 or more cards first, then tap "Move Next →"!');
  playSound('card');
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
  playSound('card');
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
  playSound('card');
  const allCards = cardGroups.flat();
  const bySuit = { '♠': [], '♥': [], '♣': [], '♦': [], 'JOKER': [] };
  allCards.forEach(c => bySuit[c.suit].push(c));
  Object.values(bySuit).forEach(arr => arr.sort((a, b) => RANK_ORDER[a.rank] - RANK_ORDER[b.rank]));
  cardGroups = Object.values(bySuit).filter(g => g.length > 0);
  selectedCardIds.clear();
  updateSelectionButton();
  renderHand();
}
