const RANK_ORDER = {'A':1,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':11,'Q':12,'K':13,'PJ':99};
const PTS_MAP = {'A':10,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':10,'Q':10,'K':10,'PJ':0};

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
