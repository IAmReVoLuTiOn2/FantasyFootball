"""ESPN playoff seeding and tiebreakers.

Per ESPN's H2H Points seeding rules:
  1. Division winners take the top seeds (only in leagues with more than one division).
  2. Everyone else is ordered by winning percentage.
  3. Teams with the same winning percentage are separated ONE SEED AT A TIME by the tiebreaker
     sequence; after each seed is assigned the sequence restarts for the teams still tied:
       - the league's chosen tiebreaker first, then the rest of the default order:
         head-to-head record, total points for, division record, total points against, coin flip.
       - head-to-head only counts if every pair of tied teams has played the same number of times.

Teams are indexes 0..n-1. A Table holds the numbers the tiebreakers look at.
"""
import random
from types import SimpleNamespace as NS

DEFAULT_SEQ = ['h2h', 'pf', 'div', 'pa', 'coin']
SCORE_BASED = ('pf', 'pa')            # can't be known for games not played yet
LABEL = {'h2h': 'head-to-head record', 'pf': 'total points for', 'div': 'division record',
         'pa': 'total points against', 'coin': 'coin flip', 'pct': 'record', 'divwin': 'division title'}


def sequence(rule):
    r = (rule or '').upper()
    if 'H2H' in r or 'HEAD' in r:
        first = 'h2h'
    elif 'AGAINST' in r:
        first = 'pa'
    elif 'DIVISION' in r:
        first = 'div'
    else:
        first = 'pf'
    return [first] + [c for c in DEFAULT_SEQ if c != first]


def table(n, wins, gp, pf, pa, hw, hg, dw, dg, div, seq, rng=None):
    """wins: wins + 0.5*ties. hw[a*n+b]: a's wins over b (ties 0.5). hg[a*n+b]: games a vs b.
    dw/dg: division wins / games. div: division id per team."""
    return NS(n=n, wins=wins, gp=gp, pf=pf, pa=pa, hw=hw, hg=hg, dw=dw, dg=dg, div=div, seq=seq, rng=rng,
              multi=len(set(div)) > 1)


def pct(T, a):
    return T.wins[a] / T.gp[a] if T.gp[a] else 0.0


def values(T, crit, cands):
    n = T.n
    if crit == 'h2h':
        counts = {T.hg[a * n + b] for i, a in enumerate(cands) for b in cands[i + 1:]}
        if len(counts) != 1 or 0 in counts:
            return None                       # not everyone played everyone equally: skip
        out = {}
        for a in cands:
            w = sum(T.hw[a * n + b] for b in cands if b != a)
            g = sum(T.hg[a * n + b] for b in cands if b != a)
            out[a] = w / g if g else 0.5
        return out
    if crit == 'pf':
        return {a: round(T.pf[a], 4) for a in cands}
    if crit == 'pa':
        return {a: round(T.pa[a], 4) for a in cands}
    if crit == 'div':
        if not T.multi:
            return None
        return {a: (T.dw[a] / T.dg[a] if T.dg[a] else 0.0) for a in cands}
    if crit == 'coin':
        if T.rng is None:
            return {a: -a for a in cands}     # deterministic stand-in when no coin is available
        return {a: T.rng.random() for a in cands}
    return None


def narrow(T, cands, unknown=()):
    """Run the tiebreaker sequence on `cands` to find who gets the next seed.

    Returns (candidates, decided_by, stuck): one candidate when decided; when a criterion in
    `unknown` is reached first, every candidate still level and stuck=True."""
    cands = list(cands)
    for crit in T.seq:
        if crit in unknown:
            return cands, crit, True
        vals = values(T, crit, cands)
        if vals is None:
            continue
        best = max(vals.values())
        cands = [a for a in cands if vals[a] == best]
        if len(cands) == 1:
            return cands, crit, False
    return cands[:1], 'coin', False


def _groups(T, idxs):
    idxs = sorted(idxs, key=lambda a: -pct(T, a))
    out, i = [], 0
    while i < len(idxs):
        j = i
        while j < len(idxs) and pct(T, idxs[j]) == pct(T, idxs[i]):
            j += 1
        out.append(idxs[i:j])
        i = j
    return out


def order_subset(T, idxs):
    out = []
    for grp in _groups(T, idxs):
        rem = list(grp)
        while rem:
            if len(rem) == 1:
                out.append(rem.pop())
                break
            pick = narrow(T, rem)[0][0]
            out.append(pick)
            rem.remove(pick)
    return out


def seed_order(T):
    """Full seeding order (best first)."""
    idxs = list(range(T.n))
    if not T.multi:
        return order_subset(T, idxs)
    winners = []
    for d in sorted(set(T.div)):
        members = [a for a in idxs if T.div[a] == d]
        winners.append(order_subset(T, members)[0])
    rest = [a for a in idxs if a not in winners]
    return order_subset(T, winners) + order_subset(T, rest)


def explain(T):
    """For each group of teams level on record: how the order between them was decided."""
    notes = []
    if T.multi:
        return notes
    for grp in _groups(T, range(T.n)):
        if len(grp) < 2:
            continue
        rem, steps = list(grp), []
        while len(rem) > 1:
            cands, crit, _ = narrow(T, rem)
            steps.append((cands[0], crit, list(rem)))
            rem.remove(cands[0])
        notes.append(NS(group=grp, steps=steps))
    return notes


def ranges(T, unknown=('pf', 'pa', 'coin')):
    """Best and worst possible seed (0-based) for every team when criteria in `unknown` could go
    any way. Exact for leagues without divisions; returns None for division leagues."""
    if T.multi:
        return None
    lo = [10 ** 9] * T.n
    hi = [-1] * T.n
    start = 0
    for grp in _groups(T, range(T.n)):
        if len(grp) == 1:
            lo[grp[0]] = hi[grp[0]] = start
        else:
            seen = set()
            size = len(grp)

            def explore(rem):
                key = frozenset(rem)
                if key in seen:
                    return
                seen.add(key)
                p = start + size - len(rem)
                if len(rem) == 1:
                    a = next(iter(rem))
                    lo[a] = min(lo[a], p)
                    hi[a] = max(hi[a], p)
                    return
                cands, _, stuck = narrow(T, sorted(rem), unknown)
                for c in (cands if stuck else cands[:1]):
                    lo[c] = min(lo[c], p)
                    hi[c] = max(hi[c], p)
                    explore(rem - {c})

            explore(frozenset(grp))
        start += len(grp)
    return lo, hi


# ---------------------------------------------------------------- bracket

def bracket_size(spots):
    s = 2
    while s < spots:
        s *= 2
    return s


def bracket_order(size):
    order = [1]
    while len(order) < size:
        m = len(order) * 2 + 1
        order = [x for s in order for x in (s, m - s)]
    return order


LOSER_POOL = 4      # the bottom four teams play the loser bracket


def run_loser_ladder(bottom, play):
    """ESPN consolation ladder for the bottom four, as this league plays it:
      Round 1: 7 v 8 (C1), 9 v 10 (C2)
      Round 2: C1 winner v C2 winner (C3), C1 loser v C2 loser (C4)
      Round 3: C3 winner v C4 winner (7th place, C5), C3 loser v C4 loser (last place, C6)
    The loser of C6 is the league loser. bottom: the four teams in seed order (best first).
    Returns (league_loser, (C6 team, C6 team))."""
    if len(bottom) < LOSER_POOL:
        return None, None
    s7, s8, s9, s10 = bottom[-LOSER_POOL:]

    def game(a, b, rnd):
        w = play(a, b, rnd)
        return w, (b if w == a else a)

    w1, l1 = game(s7, s8, 1)
    w2, l2 = game(s9, s10, 1)
    _, l3 = game(w1, w2, 2)
    _, l4 = game(l1, l2, 2)
    _, loser = game(l3, l4, 3)
    return loser, (l3, l4)


def run_bracket(seeded, reseed, play):
    """seeded: teams in seed order. play(a, b, round_no) -> winner. Byes for top seeds.

    With reseed, after each round the best remaining seed plays the worst remaining seed."""
    spots = len(seeded)
    if spots == 0:
        return None, []
    if spots == 1:
        return seeded[0], []
    seed_of = {t: i for i, t in enumerate(seeded)}
    slots = [seeded[s - 1] if s <= spots else None for s in bracket_order(bracket_size(spots))]
    rnd, finalists = 1, []
    while len(slots) > 1:
        if len(slots) == 2:
            finalists = [x for x in slots if x is not None]
        nxt = []
        for k in range(0, len(slots), 2):
            a, b = slots[k], slots[k + 1]
            nxt.append(b if a is None else a if b is None else play(a, b, rnd))
        if reseed and len(nxt) > 2:
            nxt.sort(key=lambda t: seed_of[t])
            paired = []
            for i in range(len(nxt) // 2):
                paired += [nxt[i], nxt[len(nxt) - 1 - i]]
            nxt = paired
        slots = nxt
        rnd += 1
    return slots[0], finalists
