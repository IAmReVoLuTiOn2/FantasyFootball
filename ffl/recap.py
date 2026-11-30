"""Full season recaps: the story of the season, games of the year, awards and a capsule for every team.

Finished seasons get a "Season in Review"; the season in progress gets a "Season So Far" report."""
from types import SimpleNamespace as NS

from . import history, model, stories
from .util import esc, f1, numword, ordinal, pct, pick, record, tlink


def _a(rec):
    """'a 7-6' / 'an 8-5' / 'an 11-2'."""
    return ('an ' if rec.startswith('8') or rec.startswith('11') or rec.startswith('18') else 'a ') + rec


def _score(g, tid):
    """Score line from tid's side; two decimals when the game was (nearly) tied."""
    a, b = g.score_of(tid), g.score_of(g.other(tid))
    if abs(a - b) < 0.1:
        return f'{a:.2f}-{b:.2f}' + (' (won on the league’s tiebreaker)' if a == b else '')
    return f'{f1(a)}-{f1(b)}'


def _played(S):
    return [g for g in S.games if g.played]


def _single(S):
    return [g for g in _played(S) if S.weeks_in(g.week) == 1]


def _label(S, week):
    return f'Week {week}' if week <= S.reg_weeks else f'the {S.round_name(week)}'


def _playoff_result(S, team):
    """'champion', 'runner-up', 'semifinals', ..., 'missed' (finished seasons only)."""
    if S.champion == team.id:
        return 'champion'
    if S.runner_up == team.id:
        return 'runner-up'
    lost = [g for g in S.games if g.played and g.playoff and g.tier == 'WINNERS_BRACKET' and g.involves(team.id)
            and g.winner and g.winner != team.id]
    if lost:
        return S.round_name(lost[-1].week)
    return 'missed'


def _season_streaks(S, tid):
    best_w = best_l = run_w = run_l = 0
    for g in sorted((g for g in _played(S) if not g.playoff and g.involves(tid)), key=lambda g: g.week):
        if g.winner == tid:
            run_w += 1
            run_l = 0
        elif g.winner:
            run_l += 1
            run_w = 0
        else:
            run_w = run_l = 0
        best_w, best_l = max(best_w, run_w), max(best_l, run_l)
    return best_w, best_l


def _half_split(S, tid, mid):
    first = second = 0.0
    n1 = n2 = 0
    for g in _played(S):
        if g.playoff or not g.involves(tid):
            continue
        w = 1.0 if g.winner == tid else 0.5 if g.winner == 0 else 0.0
        if g.week <= mid:
            first += w
            n1 += 1
        else:
            second += w
            n2 += 1
    return first, n1, second, n2


def season_recap(L, H, S, sim=None):
    complete = S.complete
    reg_last = S.latest_reg_week
    if reg_last == 0:
        return None
    key = ('recap', S.year)
    st = model.standings(S, reg_last)
    rows = {r.id: r for r in st}
    R = model.ratings(S, reg_last)
    n = len(S.teams)
    pf_rank = {r.id: i + 1 for i, r in enumerate(sorted(st, key=lambda r: -r.pf))}

    # ---------------------------------------------------------- headline and lede
    if complete:
        C = S.by_id[S.champion]
        crow = rows[C.id]
        headline = pick([f'{S.year} in review: {esc(C.name)} take the crown',
                         f'The {S.year} season, start to finish',
                         f'How {esc(C.name)} won {S.year}'], *key)
        dek = f'{S.year} season in review'
    else:
        lead = st[0].team
        headline = pick([f'{S.year} so far: {esc(lead.name)} set the pace',
                         f'The {S.year} season through Week {reg_last}',
                         f'Midseason report: who’s real in {S.year}?'], *key)
        dek = f'{S.year} season so far · through Week {reg_last}'

    sections = []

    # ---------------------------------------------------------- the title / title race
    if complete:
        story = stories.season_story(L, H, S)
        body = list(story.paras)
        tg = next((g for g in _played(S) if g.playoff and g.tier == 'WINNERS_BRACKET'
                   and g.week == S.reg_weeks + S.rounds and g.involves(C.id)), None)
        if tg:
            margin = tg.score_of(C.id) - tg.score_of(tg.other(C.id))
            weeks = S.weeks_in(tg.week)
            kind = ('wasn’t close' if margin >= 40 * weeks else 'went down to the wire' if margin < 8
                    else 'was decided by a comfortable margin')
            body.append((f'The {numword(weeks)}-week title matchup ' if weeks > 1 else 'The title game ')
                        + f'{kind}: {f1(margin)} points separated the two teams.')
        sections.append(('The champion', body))
    elif sim:
        fav = max(S.teams, key=lambda t: sim.team[t.id].title)
        p = sim.team[fav.id].title
        contenders = sorted(S.teams, key=lambda t: -sim.team[t.id].title)[:3]
        body = [f'{tlink(st[0].team)} lead the league at {stories.rec_of(st[0])} after {numword(reg_last)} weeks. '
                f'The model makes {tlink(fav)} the title favorite at {pct(p)}, followed by '
                + ' and '.join(f'{tlink(t)} ({pct(sim.team[t.id].title)})' for t in contenders[1:]) + '.']
        sections.append(('The title race', body))

    # ---------------------------------------------------------- how the regular season unfolded
    body = []
    leaders = [model.standings(S, w)[0].team for w in range(1, reg_last + 1)]
    weeks_on_top = {}
    for t in leaders:
        weeks_on_top[t.id] = weeks_on_top.get(t.id, 0) + 1
    changes = sum(1 for a, b in zip(leaders, leaders[1:]) if a.id != b.id)
    top = st[0]
    most = max(weeks_on_top, key=weeks_on_top.get)
    if len(weeks_on_top) == 1:
        body.append(f'{tlink(top.team)} were in first place after every single week, wire to wire, '
                    f'{"finishing" if S.reg_done else "and sit"} at {stories.rec_of(top)}.')
    elif most == top.id:
        body.append(f'First place changed hands {numword(changes)} time{"s" if changes != 1 else ""}, but '
                    f'{tlink(top.team)} spent {numword(weeks_on_top[most])} of {numword(reg_last)} weeks on top and '
                    f'{"finished the regular season" if S.reg_done else "are"} in first at {stories.rec_of(top)}.')
    else:
        body.append(f'First place changed hands {numword(changes)} time{"s" if changes != 1 else ""}. '
                    f'{tlink(S.by_id[most])} spent the most weeks on top ({numword(weeks_on_top[most])}), but '
                    f'{tlink(top.team)} {"finished the regular season" if S.reg_done else "are"} in first at '
                    f'{stories.rec_of(top)}.')

    mid = reg_last // 2
    if mid >= 3:
        splits = {}
        for r in st:
            a, n1, b, n2 = _half_split(S, r.id, mid)
            if n1 and n2:
                splits[r.id] = (b / n2 - a / n1, a, n1, b, n2)
        if splits:
            riser = max(splits, key=lambda k: splits[k][0])
            faller = min(splits, key=lambda k: splits[k][0])
            s1, s2 = splits[riser], splits[faller]
            bits = []
            if s1[0] >= 0.25:
                bits.append(f'{tlink(S.by_id[riser])} were the second-half story, going {s1[3]:g}-{s1[4] - s1[3]:g} '
                            f'after a {s1[1]:g}-{s1[2] - s1[1]:g} start.')
            if s2[0] <= -0.25:
                bits.append(f'{tlink(S.by_id[faller])} went the other way: {s2[1]:g}-{s2[2] - s2[1]:g} through Week {mid}, '
                            f'{s2[3]:g}-{s2[4] - s2[3]:g} since.')
            if bits:
                body.append(' '.join(bits))

    streaks = {r.id: _season_streaks(S, r.id) for r in st}
    sw = max(streaks, key=lambda k: streaks[k][0])
    sl = max(streaks, key=lambda k: streaks[k][1])
    line = []
    if streaks[sw][0] >= 3:
        line.append(f'The longest winning streak belonged to {tlink(S.by_id[sw])} ({numword(streaks[sw][0])} straight)')
    if streaks[sl][1] >= 3:
        line.append(f'the longest skid to {tlink(S.by_id[sl])} ({numword(streaks[sl][1])} straight losses)')
    if line:
        body.append('; '.join(line) + '.')

    if S.reg_done and len(st) > S.playoff_teams:
        last_in, first_out = st[S.playoff_teams - 1], st[S.playoff_teams]
        if last_in.pct == first_out.pct:
            body.append(f'The final playoff spot came down to a tiebreaker: {tlink(last_in.team)} and {tlink(first_out.team)} '
                        f'both finished {stories.rec_of(last_in)}, and {tlink(last_in.team)} got in on points for '
                        f'({f1(last_in.pf)} to {f1(first_out.pf)}).')
        else:
            body.append(f'{tlink(last_in.team)} took the last playoff spot at {stories.rec_of(last_in)}; '
                        f'{tlink(first_out.team)} ({stories.rec_of(first_out)}) were the first team out.')
    sections.append(('How the regular season unfolded' if S.reg_done else 'How it’s unfolded', body))

    # ---------------------------------------------------------- games of the year
    games = []
    played = _played(S)
    upsets = []
    for g in played:
        if g.week < 2 or not g.winner:
            continue
        p = model.win_prob(model.ratings(S, g.week - 1), g.winner, g.other(g.winner))
        upsets.append((p, g))
    if upsets:
        p, g = min(upsets, key=lambda x: x[0])
        w, l = S.by_id[g.winner], S.by_id[g.other(g.winner)]
        games.append(('Biggest upset', f'{tlink(w)} beat {tlink(l)} {_score(g, w.id)} in '
                                       f'{_label(S, g.week)} with only {_a(pct(p))} chance going in.'))
    single = _single(S)
    if single:
        sides = [(g.score_of(t), t, g) for g in single for t in (g.home, g.away)]
        hi = max(sides, key=lambda x: x[0])
        lo = min(sides, key=lambda x: x[0])
        games.append(('Best week', f'{tlink(S.by_id[hi[1]])} scored {f1(hi[0])} against {tlink(S.by_id[hi[2].other(hi[1])])} in '
                                   f'{_label(S, hi[2].week)}, the high-water mark of the season.'))
        games.append(('Worst week', f'{tlink(S.by_id[lo[1]])} managed just {f1(lo[0])} in {_label(S, lo[2].week)}.'))
        decided = [g for g in single if g.winner]
        if decided:
            bl = max(decided, key=lambda g: abs(g.hs - g.as_))
            cl = min(decided, key=lambda g: abs(g.hs - g.as_))
            sh = max(decided, key=lambda g: g.hs + g.as_)
            for label, g, tail in (('Biggest blowout', bl, lambda g: f'by {f1(abs(g.hs - g.as_))} points '),
                                   ('Closest finish', cl, lambda g: '' if g.hs == g.as_ else
                                    f'by {abs(g.hs - g.as_):.2f} ' if abs(g.hs - g.as_) < 1 else f'by {f1(abs(g.hs - g.as_))} '),
                                   ('Shootout of the year', sh, lambda g: f'in a {f1(g.hs + g.as_)}-point game ')):
                w, l = S.by_id[g.winner], S.by_id[g.other(g.winner)]
                games.append((label, f'{tlink(w)} beat {tlink(l)} {_score(g, w.id)} '
                                     f'{tail(g)}({_label(S, g.week)}).'))

    # ---------------------------------------------------------- awards
    awards = []
    pr = model.power_rankings(S, reg_last)
    mvp = pr[0]
    awards.append(('Team of the Year' if complete else 'Team of the Year (so far)', mvp.team,
                   f'{stories.rec_of(mvp.row)}, {f1(mvp.row.pf)} points, the league’s best rating ({f1(mvp.mu)}/wk)'))
    scorer = max(st, key=lambda r: r.pf)
    awards.append(('Scoring Title', scorer.team, f'{f1(scorer.pf)} points ({f1(scorer.ppg)} per week)'))
    prev = L.season(S.year - 1)
    if prev:
        prev_rows = {r.team.owner_id: r for r in model.standings(prev)}
        deltas = [(r.pct - prev_rows[r.team.owner_id].pct, r) for r in st if r.team.owner_id in prev_rows and r.gp]
        if deltas:
            up = max(deltas, key=lambda x: x[0])
            down = min(deltas, key=lambda x: x[0])
            if up[0] > 0:
                awards.append(('Most Improved', up[1].team, f'{stories.rec_of(prev_rows[up[1].team.owner_id])} in '
                                                            f'{prev.year} → {stories.rec_of(up[1])}'))
            if down[0] < 0:
                awards.append(('Biggest Step Back', down[1].team, f'{stories.rec_of(prev_rows[down[1].team.owner_id])} in '
                                                                  f'{prev.year} → {stories.rec_of(down[1])}'))
    lucky = max(st, key=lambda r: r.luck)
    unlucky = min(st, key=lambda r: r.luck)
    if lucky.luck >= 0.75:
        awards.append(('Luckiest Team', lucky.team, f'{f1(lucky.luck)} more wins than their all-play record '
                                                    f'({lucky.ap_w}-{lucky.ap_l}) suggests'))
    if unlucky.luck <= -0.75:
        awards.append(('Unluckiest Team', unlucky.team, f'{f1(-unlucky.luck)} fewer wins than their all-play record '
                                                        f'({unlucky.ap_w}-{unlucky.ap_l}) suggests'))
    tough = max(st, key=lambda r: r.pa)
    awards.append(('Toughest Schedule', tough.team, f'{f1(tough.pa)} points scored against them, most in the league'))
    lost_team = model.league_loser(S)
    lad = model.loser_ladder(S, model.bottom_teams(S)) if lost_team else None
    if lost_team:
        g6 = lad.last_game if lad else None
        opp = S.by_id[g6.other(lost_team.id)] if g6 and g6.involves(lost_team.id) else None
        awards.append(('League Loser', lost_team, f'lost the last-place game to {opp.name}' if opp else 'lost the loser bracket'))
    elif S.reg_done:
        awards.append(('Last Place', st[-1].team, f'{stories.rec_of(st[-1])}, {f1(st[-1].pf)} points'))

    # ---------------------------------------------------------- team capsules
    order = sorted(S.teams, key=lambda t: t.final_rank or 99) if complete else [r.team for r in st]
    capsules = []
    for t in order:
        r = rows[t.id]
        bw, bl_ = streaks[t.id]
        my = [g.score_of(t.id) for g in single if g.involves(t.id)]
        best = max(my) if my else 0
        ck = ('cap', S.year, t.id)
        stats = (f'{stories.rec_of(r)} · {f1(r.pf)} PF ({ordinal(pf_rank[t.id])}) · '
                 f'all-play {r.ap_w}-{r.ap_l} · best week {f1(best)}')
        if complete:
            res = _playoff_result(S, t)
            seed = t.seed or r.rank
            if res == 'champion':
                text = pick([f'The champs. Went {stories.rec_of(r)} as the {ordinal(seed)} seed and peaked at exactly the right time.',
                             f'Went {stories.rec_of(r)} as the {ordinal(seed)} seed and finished the job. Nothing else to say.'], *ck)
                if bw >= 3:
                    text += f' Best run: {numword(bw)} straight wins.'
            elif res == 'runner-up':
                text = pick([f'One game short. A {stories.rec_of(r)} season ended in the title game.',
                             f'So close: the {ordinal(seed)} seed made the final and came up a win short.'], *ck)
            elif lost_team and lost_team.id == t.id:
                res = 'loser'
                opp = S.by_id[lad.last_game.other(t.id)] if lad and lad.last_game and lad.last_game.involves(t.id) else None
                text = (f'The {S.year} league loser. Went {stories.rec_of(r)}, landed in the loser bracket'
                        + (f' and dropped the last-place game to {tlink(opp)}' if opp else '') + '. Enjoy the punishment.')
            elif res == 'missed':
                if r.rank == n:
                    text = pick([f'Last place at {stories.rec_of(r)}. There’s always next year.',
                                 f'{_a(stories.rec_of(r)).capitalize()} season to forget. Bottom of the standings.'], *ck)
                elif r.luck <= -1:
                    text = (f'Better than the record says: scored {f1(r.pf)} ({ordinal(pf_rank[t.id])} in the league) but '
                            f'missed the playoffs at {stories.rec_of(r)}. The schedule did them no favors.')
                else:
                    text = pick([f'Missed the playoffs at {stories.rec_of(r)}, finishing {ordinal(r.rank)} in the standings.',
                                 f'{stories.rec_of(r)} and home for the playoffs. {ordinal(r.rank).capitalize()} in the standings.'], *ck)
            else:
                text = pick([f'Made the playoffs as the {ordinal(seed)} seed and went out in the {res}.',
                             f'{_a(stories.rec_of(r)).capitalize()} regular season and a {res} exit as the {ordinal(seed)} seed.'], *ck)
            tag = {'champion': '\U0001F3C6 Champion', 'runner-up': 'Runner-up', 'missed': 'Missed playoffs',
                   'loser': '\U0001F6BD League loser'}.get(res, f'Lost in {res}')
        else:
            o = sim.team[t.id] if sim else None
            text = ''
            if o:
                if o.playoff >= 0.995:
                    text = f'Sitting {ordinal(r.rank)} and all but locked into the playoffs, with {pct(o.title)} title odds.'
                elif o.playoff <= 0.005:
                    text = f'{ordinal(r.rank).capitalize()} at {stories.rec_of(r)}; the playoffs are out of reach.'
                else:
                    text = f'{ordinal(r.rank).capitalize()} at {stories.rec_of(r)} with {pct(o.playoff)} playoff odds.'
                if o.loser is not None and o.loser >= 0.05:
                    text += f' {pct(o.loser)} chance of being the league loser.'
            if bw >= 3:
                text += f' Best run: {numword(bw)} straight wins.'
            if r.luck >= 1.5:
                text += ' The record flatters them a bit.'
            elif r.luck <= -1.5:
                text += ' Better than their record.'
            tag = f'{ordinal(r.rank)} place'
        capsules.append(NS(team=t, tag=tag, stats=stats, text=stories.polish(text)))

    return NS(headline=stories.polish(headline), dek=dek, byline=stories.byline(*key), complete=complete,
              sections=[(title, [stories.polish(p) for p in paras]) for title, paras in sections],
              games=[(a, stories.polish(b)) for a, b in games], awards=awards, capsules=capsules)
