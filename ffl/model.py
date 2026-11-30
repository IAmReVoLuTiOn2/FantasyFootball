"""Standings, team ratings, betting lines, Monte Carlo playoff odds and exact clinch math."""
import itertools
import math
import random
import statistics
from functools import lru_cache
from types import SimpleNamespace as NS

from . import tiebreak as tb
from .util import half, moneyline, phi

ALL = 99            # "through week ALL" = everything played so far
PRIOR_GAMES = 3     # ratings shrink toward league average as if each team had 3 average games
SIMS = 10000
EXACT_MAX = 12      # enumerate every remaining outcome when this many games (or fewer) are left


# ---------------------------------------------------------------- ratings & lines

@lru_cache(maxsize=None)
def ratings(S, through=ALL):
    scores = {t.id: [] for t in S.teams}
    for g in S.games:
        if g.played and g.week <= through:
            scores[g.home].append(g.hs)
            scores[g.away].append(g.as_)
    every = [x for v in scores.values() for x in v]
    mean = sum(every) / len(every) if every else 110.0
    ss, df = 0.0, 0
    for v in scores.values():
        if len(v) > 1:
            m = sum(v) / len(v)
            ss += sum((x - m) ** 2 for x in v)
            df += len(v) - 1
    sd = math.sqrt(ss / df) if df >= 10 else 25.0
    sd = min(max(sd, 12.0), 45.0)
    mu = {tid: (sum(v) + PRIOR_GAMES * mean) / (len(v) + PRIOR_GAMES) for tid, v in scores.items()}
    recent = {tid: (sum(v[-3:]) / len(v[-3:]) if v else mean) for tid, v in scores.items()}
    avg = {tid: (sum(v) / len(v) if v else mean) for tid, v in scores.items()}
    return NS(mu=mu, sd=sd, mean=mean, scores=scores, recent=recent, avg=avg)


def win_prob(R, a, b):
    return phi((R.mu[a] - R.mu[b]) / (R.sd * math.sqrt(2)))


def line(R, home, away):
    p = win_prob(R, home, away)
    diff = R.mu[home] - R.mu[away]
    fav, dog = (home, away) if diff >= 0 else (away, home)
    return NS(home=home, away=away, p_home=p, p_fav=max(p, 1 - p), fav=fav, dog=dog,
              spread=abs(half(diff)), total=half(R.mu[home] + R.mu[away]),
              ml_home=moneyline(p), ml_away=moneyline(1 - p),
              ml_fav=moneyline(max(p, 1 - p)), ml_dog=moneyline(min(p, 1 - p)),
              proj_home=R.mu[home], proj_away=R.mu[away])


# ---------------------------------------------------------------- tiebreaker inputs

def base_stats(S, through=ALL):
    """Everything the tiebreakers look at, from regular-season games played through `through`."""
    ids = [t.id for t in S.teams]
    ix = {tid: i for i, tid in enumerate(ids)}
    n = len(ids)
    B = NS(ids=ids, ix=ix, n=n, wins=[0.0] * n, gp=[0] * n, pf=[0.0] * n, pa=[0.0] * n,
           hw=[0.0] * (n * n), hg=[0] * (n * n), dw=[0.0] * n, dg=[0] * n,
           div=[t.division for t in S.teams], seq=tb.sequence(S.seed_rule))
    for g in S.games:
        if g.played and not g.playoff and g.week <= through:
            h, a = ix[g.home], ix[g.away]
            res = 1.0 if g.winner == g.home else 0.0 if g.winner == g.away else 0.5
            apply_result(B, h, a, res, g.hs, g.as_)
    return B


def apply_result(B, h, a, res, hs=0.0, as_=0.0):
    """res = home's share of the win (1, 0 or 0.5)."""
    n = B.n
    B.wins[h] += res
    B.wins[a] += 1 - res
    B.gp[h] += 1
    B.gp[a] += 1
    B.pf[h] += hs
    B.pf[a] += as_
    B.pa[h] += as_
    B.pa[a] += hs
    B.hw[h * n + a] += res
    B.hw[a * n + h] += 1 - res
    B.hg[h * n + a] += 1
    B.hg[a * n + h] += 1
    if B.div[h] == B.div[a]:
        B.dw[h] += res
        B.dw[a] += 1 - res
        B.dg[h] += 1
        B.dg[a] += 1


def copy_stats(B):
    return NS(ids=B.ids, ix=B.ix, n=B.n, wins=B.wins[:], gp=B.gp[:], pf=B.pf[:], pa=B.pa[:], hw=B.hw[:],
              hg=B.hg[:], dw=B.dw[:], dg=B.dg[:], div=B.div, seq=B.seq)


def to_table(B, rng=None):
    return tb.table(B.n, B.wins, B.gp, B.pf, B.pa, B.hw, B.hg, B.dw, B.dg, B.div, B.seq, rng)


# ---------------------------------------------------------------- standings

def _streak(results):
    if not results:
        return NS(kind='', n=0)
    last, k = results[-1], 0
    for r in reversed(results):
        if r != last:
            break
        k += 1
    return NS(kind=last, n=k)


@lru_cache(maxsize=None)
def standings(S, through=ALL):
    """Teams in seed order, using the league's full tiebreaker rules."""
    B = base_stats(S, through)
    rows = {t.id: NS(id=t.id, team=t, w=0, l=0, t=0, pf=0.0, pa=0.0, results=[], weeks=[],
                     ap_w=0, ap_l=0, ap_t=0) for t in S.teams}
    weekly = {}
    for g in S.games:
        if not g.played or g.playoff or g.week > through:
            continue
        h, a = rows[g.home], rows[g.away]
        h.pf += g.hs; h.pa += g.as_; a.pf += g.as_; a.pa += g.hs
        if g.winner == g.home:
            h.w += 1; a.l += 1; h.results.append('W'); a.results.append('L')
        elif g.winner == g.away:
            a.w += 1; h.l += 1; a.results.append('W'); h.results.append('L')
        else:
            h.t += 1; a.t += 1; h.results.append('T'); a.results.append('T')
        h.weeks.append(g.week)
        a.weeks.append(g.week)
        weekly.setdefault(g.week, []).extend([(g.home, g.hs), (g.away, g.as_)])
    for pairs in weekly.values():
        for tid, s in pairs:
            for oid, s2 in pairs:
                if oid == tid:
                    continue
                r = rows[tid]
                if s > s2:
                    r.ap_w += 1
                elif s < s2:
                    r.ap_l += 1
                else:
                    r.ap_t += 1
    for r in rows.values():
        r.gp = r.w + r.l + r.t
        r.pct = (r.w + 0.5 * r.t) / r.gp if r.gp else 0.0
        ap = r.ap_w + r.ap_l + r.ap_t
        r.ap_pct = (r.ap_w + 0.5 * r.ap_t) / ap if ap else 0.0
        r.xw = r.ap_pct * r.gp
        r.luck = (r.w + 0.5 * r.t) - r.xw
        r.streak = _streak(r.results)
        r.last5 = r.results[-5:]
        r.ppg = r.pf / r.gp if r.gp else 0.0
    order = tb.seed_order(to_table(B))
    out = [rows[B.ids[i]] for i in order]
    for k, r in enumerate(out):
        r.rank = k + 1
    return out


def standings_map(S, through=ALL):
    return {r.id: r for r in standings(S, through)}


def tie_notes(S):
    """How each group of teams currently level on record is being separated."""
    B = base_stats(S)
    out = []
    for note in tb.explain(to_table(B)):
        out.append(NS(teams=[S.teams[i] for i in note.group],
                      steps=[NS(team=S.teams[pick], by=crit, among=[S.teams[i] for i in among])
                             for pick, crit, among in note.steps]))
    return out


# ---------------------------------------------------------------- simulation

def bracket_size(spots):
    return tb.bracket_size(spots)


def bracket_order(size):
    return tb.bracket_order(size)


@lru_cache(maxsize=None)
def simulate(S, through=ALL, n=SIMS, seed=20260, live=None):
    """live: optional tuple of ((week, team_id), (mean, sd)) for games in progress. Those games are
    simulated from the live projection instead of the team's season rating."""
    live = dict(live or ())
    R = ratings(S, through)
    B0 = base_stats(S, through)
    ids, ix, N = B0.ids, B0.ix, B0.n
    mu = [R.mu[t] for t in ids]
    sd = R.sd

    rem = [g for g in S.games if not g.playoff and not (g.played and g.week <= through)]
    rh = [ix[g.home] for g in rem]
    ra = [ix[g.away] for g in rem]
    # per remaining game: (mean_h, sd_h, mean_a, sd_a)
    dist = []
    for g, h, a in zip(rem, rh, ra):
        lh, la = live.get((g.week, g.home)), live.get((g.week, g.away))
        if lh and la:
            dist.append((lh[0], lh[1], la[0], la[1]))
        else:
            dist.append((mu[h], sd, mu[a], sd))
    next_week = min((g.week for g in rem), default=None)
    nxt = [i for i, g in enumerate(rem) if g.week == next_week]

    spots = min(S.playoff_teams, N)
    byes = tb.bracket_size(spots) - spots if spots >= 2 else 0

    fixed = None
    if not rem and through >= S.reg_weeks:
        seeded = sorted((t for t in S.teams if 0 < t.seed <= spots), key=lambda t: t.seed)
        if len(seeded) == spots:
            fixed = [ix[t.id] for t in seeded]
            fixed += [i for i in tb.seed_order(to_table(B0)) if i not in fixed]
    actual = {}
    for g in S.games:
        if g.played and g.playoff and g.week <= through and g.winner:
            actual[(g.week, frozenset((g.home, g.away)))] = g.winner

    rng = random.Random(seed)
    gauss = rng.gauss
    seed_ct = [[0] * spots for _ in range(N)]
    po, bye, title, final, last, wins_sum = ([0] * N for _ in range(6))
    has_ladder = N >= spots + tb.LOSER_POOL
    in_lb, in_lgame, loser = ([0] * N for _ in range(3))
    cw_n, cw_in, cl_n, cl_in = ([0] * N for _ in range(4))
    K = len(nxt)
    root = [[[0, 0, 0, 0] for _ in range(K)] for _ in range(N)]
    pos = [0] * N

    def play(a, b, rnd):
        week = S.reg_weeks + rnd
        known = actual.get((week, frozenset((ids[a], ids[b]))))
        if known:
            return ix[known]
        la, lb = live.get((week, ids[a])), live.get((week, ids[b]))
        if la and lb:
            sa, sb = la[0] + la[1] * gauss(), lb[0] + lb[1] * gauss()
        else:
            weeks = S.round_len.get(rnd, 1)
            sa = mu[a] * weeks + sd * math.sqrt(weeks) * gauss()
            sb = mu[b] * weeks + sd * math.sqrt(weeks) * gauss()
        if sa == sb:                                  # tied playoff game: higher seed advances
            return a if pos[a] < pos[b] else b
        return a if sa > sb else b

    for _ in range(n):
        B = copy_stats(B0)
        hw = [False] * len(rem)
        for i in range(len(rem)):
            h, a = rh[i], ra[i]
            mh, sdh, ma, sda = dist[i]
            sh, sa = mh + sdh * gauss(), ma + sda * gauss()
            hw[i] = sh >= sa
            apply_result(B, h, a, 1.0 if hw[i] else 0.0, sh, sa)
        order = fixed or tb.seed_order(to_table(B, rng))
        inset = [0] * N
        for k, t in enumerate(order):
            pos[t] = k
            if k < spots:
                seed_ct[t][k] += 1
                po[t] += 1
                inset[t] = 1
            if k < byes:
                bye[t] += 1
            wins_sum[t] += B.wins[t]
        last[order[-1]] += 1
        for k, i in enumerate(nxt):
            h, a = rh[i], ra[i]
            w, l = (h, a) if hw[i] else (a, h)
            cw_n[w] += 1; cw_in[w] += inset[w]
            cl_n[l] += 1; cl_in[l] += inset[l]
            for t in range(N):
                r = root[t][k]
                if hw[i]:
                    r[0] += 1; r[1] += inset[t]
                else:
                    r[2] += 1; r[3] += inset[t]
        if spots >= 2:
            champ, finalists = tb.run_bracket(order[:spots], S.reseed, play)
            title[champ] += 1
            for f in finalists:
                final[f] += 1
        if has_ladder:
            bottom = order[N - tb.LOSER_POOL:]
            for t in bottom:
                in_lb[t] += 1
            lost, last_game = tb.run_loser_ladder(bottom, play)
            loser[lost] += 1
            for t in last_game:
                in_lgame[t] += 1

    team = {}
    for i, tid in enumerate(ids):
        team[tid] = NS(playoff=po[i] / n, bye=bye[i] / n, title=title[i] / n, final=final[i] / n,
                       last=last[i] / n, seeds=[c / n for c in seed_ct[i]], proj_wins=wins_sum[i] / n,
                       loser_bracket=in_lb[i] / n if has_ladder else None,
                       loser_game=in_lgame[i] / n if has_ladder else None,
                       loser=loser[i] / n if has_ladder else None,
                       if_win=cw_in[i] / cw_n[i] if cw_n[i] else None,
                       if_loss=cl_in[i] / cl_n[i] if cl_n[i] else None)
    rooting = {}
    for t, tid in enumerate(ids):
        lst = []
        for k, i in enumerate(nxt):
            g = rem[i]
            if g.involves(tid):
                continue
            r = root[t][k]
            if not r[0] or not r[2]:
                continue
            ph, pa = r[1] / r[0], r[3] / r[2]
            if abs(ph - pa) >= 0.01:
                lst.append(NS(game=g, root_for=g.home if ph > pa else g.away,
                              against=g.away if ph > pa else g.home,
                              swing=abs(ph - pa), p_good=max(ph, pa), p_bad=min(ph, pa)))
        rooting[tid] = sorted(lst, key=lambda x: -x.swing)
    return NS(n=n, team=team, rooting=rooting, next_week=next_week, next_games=[rem[i] for i in nxt],
              spots=spots, byes=byes, ratings=R, through=through, has_ladder=has_ladder)


def loser_ladder(S, bottom):
    """The loser bracket as it stands, from actual results where played.

    bottom: the four bottom teams in seed order. Returns rounds of matches
    [(label, a, b, game_or_None)] where a/b are Teams or None when still undecided,
    plus the league loser (Team or None) and the last-place game."""
    if len(bottom) < tb.LOSER_POOL:
        return None
    s7, s8, s9, s10 = bottom[-tb.LOSER_POOL:]

    def find(a, b, rnd):
        if a is None or b is None:
            return None
        week = S.reg_weeks + rnd
        return next((g for g in S.games if g.week == week and g.involves(a.id) and g.involves(b.id)), None)

    def result(a, b, g):
        if g and g.played and g.winner:
            w = S.by_id[g.winner]
            return w, (b if w is a else a)
        return None, None

    g1, g2 = find(s7, s8, 1), find(s9, s10, 1)
    w1, l1 = result(s7, s8, g1)
    w2, l2 = result(s9, s10, g2)
    g3, g4 = find(w1, w2, 2), find(l1, l2, 2)
    w3, l3 = result(w1, w2, g3)
    w4, l4 = result(l1, l2, g4)
    g5, g6 = find(w3, w4, 3), find(l3, l4, 3)
    _, lost = result(l3, l4, g6)
    rounds = [
        (1, [('Game 1', s7, s8, g1), ('Game 2', s9, s10, g2)]),
        (2, [('Winners’ game', w1, w2, g3), ('Losers’ game', l1, l2, g4)]),
        (3, [('7th-place game', w3, w4, g5), ('Last-place game', l3, l4, g6)]),
    ]
    return NS(rounds=rounds, loser=lost, last_game=g6, last_pair=(l3, l4))


def bottom_teams(S):
    """The four teams in (or headed for) the loser bracket, in seed order."""
    n = len(S.teams)
    if n < S.playoff_teams + tb.LOSER_POOL:
        return []
    if S.reg_done:
        seeded = sorted((t for t in S.teams if t.seed), key=lambda t: t.seed)
        if len(seeded) == n:
            return seeded[-tb.LOSER_POOL:]
    return [r.team for r in standings(S)][-tb.LOSER_POOL:]


def league_loser(S):
    """The season's league loser once decided (from ESPN's final ranking, else the ladder)."""
    if S.complete:
        last = next((t for t in S.teams if t.final_rank == len(S.teams)), None)
        if last:
            return last
    lad = loser_ladder(S, bottom_teams(S)) if S.reg_done else None
    return lad.loser if lad else None


def sim_at(S, week):
    """Odds as they stood after `week`. The latest week gets the full run; older weeks a lighter one."""
    week = max(0, min(week, S.latest_reg_week))
    if week >= S.latest_reg_week:
        return simulate(S, ALL if S.last_played_week <= S.reg_weeks else S.reg_weeks)
    return simulate(S, week, n=1500)


def odds_history(S):
    """Playoff and title odds after each week of the regular season, for charts."""
    return [(w, {tid: (v.playoff, v.title) for tid, v in sim_at(S, w).team.items()})
            for w in range(0, S.latest_reg_week + 1)]


# ---------------------------------------------------------------- exact clinch / elimination

@lru_cache(maxsize=None)
def clinch(S):
    """Mathematical clinch/elimination using the league's real tiebreakers.

    Results already played settle head-to-head and division-record tiebreakers exactly. Points-based
    tiebreakers (and coin flips) depend on points not scored yet, so they are allowed to go either way."""
    B0 = base_stats(S)
    ids, ix, N = B0.ids, B0.ix, B0.n
    st = standings(S)
    rows = {r.id: r for r in st}
    spots = min(S.playoff_teams, N)
    byes = tb.bracket_size(spots) - spots if spots >= 2 else 0
    rem = [g for g in S.games if not g.playoff and not g.played]
    res = {tid: NS(clinched=False, eliminated=False, bye=False, no_bye=byes == 0, exact=True,
                   win_clinches=False, win_bye=False, loss_eliminates=False, next_game=None) for tid in ids}

    if not rem:
        for t in S.teams:
            seed = t.seed or rows[t.id].rank
            r = res[t.id]
            r.clinched, r.eliminated = seed <= spots, seed > spots
            r.bye, r.no_bye = seed <= byes, seed > byes
        return res

    next_week = min(g.week for g in rem)
    gi = [-1] * N
    for i, g in enumerate(rem):
        if g.week == next_week:
            gi[ix[g.home]] = gi[ix[g.away]] = i
            res[g.home].next_game = res[g.away].next_game = g
    h = [ix[g.home] for g in rem]
    a = [ix[g.away] for g in rem]
    n = len(rem)

    if S.multi_div:
        for r in res.values():
            r.exact = False
        return res

    if n <= EXACT_MAX:
        any_in, all_in = [False] * N, [True] * N
        any_bye, all_bye = [False] * N, [True] * N
        win_in, win_bye, loss_any = [True] * N, [True] * N, [False] * N
        for bits in itertools.product((1.0, 0.0), repeat=n):
            B = copy_stats(B0)
            for i in range(n):
                apply_result(B, h[i], a[i], bits[i])
            lo, hi = tb.ranges(to_table(B))
            for t in range(N):
                best, worst = lo[t] < spots, hi[t] < spots
                bbest, bworst = lo[t] < byes, hi[t] < byes
                if best: any_in[t] = True
                if not worst: all_in[t] = False
                if bbest: any_bye[t] = True
                if not bworst: all_bye[t] = False
                k = gi[t]
                if k >= 0:
                    won = (h[k] == t) == (bits[k] == 1.0)
                    if won:
                        if not worst: win_in[t] = False
                        if not bworst: win_bye[t] = False
                    elif best:
                        loss_any[t] = True
        for t, tid in enumerate(ids):
            r = res[tid]
            r.clinched, r.eliminated = all_in[t], not any_in[t]
            r.bye, r.no_bye = all_bye[t] and byes > 0, not any_bye[t]
            if gi[t] >= 0:
                r.win_clinches = win_in[t] and not r.clinched
                r.win_bye = win_bye[t] and byes > 0 and not r.bye
                r.loss_eliminates = not loss_any[t] and not r.eliminated
        return res

    # too many games left to enumerate: safe bounds that ignore tiebreakers
    left = [0] * N
    for i in range(n):
        left[h[i]] += 1
        left[a[i]] += 1
    maxw = [B0.wins[t] + left[t] for t in range(N)]
    for t, tid in enumerate(ids):
        r = res[tid]
        r.exact = False
        above_for_sure = sum(1 for o in range(N) if o != t and B0.wins[o] > maxw[t])
        could_tie_or_pass = sum(1 for o in range(N) if o != t and maxw[o] >= B0.wins[t])
        r.eliminated = above_for_sure >= spots
        r.clinched = could_tie_or_pass < spots
        r.no_bye = above_for_sure >= byes
        r.bye = byes > 0 and could_tie_or_pass < byes
    return res


# ---------------------------------------------------------------- power rankings

def _z(vals):
    m = statistics.fmean(vals)
    s = statistics.pstdev(vals) or 1.0
    return [(v - m) / s for v in vals]


@lru_cache(maxsize=None)
def power_rankings(S, through=ALL):
    st = standings(S, through)
    R = ratings(S, through)
    zm = _z([R.mu[r.id] for r in st])
    zp = _z([r.pct for r in st])
    zr = _z([R.recent[r.id] for r in st])
    rows = []
    for i, r in enumerate(st):
        rows.append(NS(id=r.id, team=r.team, row=r, mu=R.mu[r.id], recent=R.recent[r.id],
                       score=0.5 * zm[i] + 0.3 * zp[i] + 0.2 * zr[i]))
    rows.sort(key=lambda x: (-x.score, x.row.rank))
    for k, x in enumerate(rows):
        x.rank = k + 1
    return rows
