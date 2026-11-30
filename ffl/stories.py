"""Template-driven sportswriting: recaps, previews, power-ranking blurbs, storylines, season stories.

Every choice of wording is seeded by the game/week/team, so rebuilding the site gives the same text."""
import re
from types import SimpleNamespace as NS

from . import history, model
from .util import esc, f1, half, numword, ordinal, pct, pick, record, tlink

WRITERS = ['Dana Pruitt, Senior Fantasy Correspondent', 'Marco Villanueva, League Insider',
           'Ellie Thibodeaux, Staff Writer', 'Grant Osei, Columnist', 'Nadia Brooks, Playoff Analyst',
           'Hank Morrow, Beat Reporter']


def byline(*key):
    return pick(WRITERS, 'byline', *key)


_POSS = re.compile(r's((?:</a>)?)’s\b')


def polish(text):
    """'Pirates’s' -> 'Pirates’' (also when the name is a link)."""
    return _POSS.sub(lambda m: 's' + m.group(1) + '’', text)


def finish(story):
    story.headline = polish(story.headline)
    story.paras = [polish(p) for p in story.paras]
    return story


def plural(n, word):
    return f'{numword(n)} {word}' + ('' if n == 1 else 's')


def rec_of(row):
    return record(row.w, row.l, row.t)


def streak_txt(row):
    s = row.streak
    if s.n >= 2 and s.kind == 'W':
        return f', winners of {numword(s.n)} straight'
    if s.n >= 2 and s.kind == 'L':
        return f', losers of {numword(s.n)} straight'
    return ''


def series_txt(H, a, b, upto=None):
    """'Jordan leads the all-time series 5-3' from a's point of view (a, b are Teams)."""
    s = history.series(H, a.owner_id, b.owner_id)
    games = [x for x in s.games if upto is None or (x.year, x.week) <= upto]
    w = sum(1 for x in games if x.game.winner == x.home.id and x.home.owner_id == a.owner_id
            or x.game.winner == x.away.id and x.away.owner_id == a.owner_id)
    t = sum(1 for x in games if x.game.winner == 0)
    l = len(games) - w - t
    return NS(w=w, l=l, t=t, n=len(games), games=games)


# ================================================================ recaps

HEAD = {
    'upset': ['{Wn} stun {Ln} as {spread}-point underdogs', 'Upset alert: {Wn} topple {Ln}',
              '{Ln} fall flat against underdog {Wn}', '{Wn} shock {Ln}, {ws}-{ls}'],
    'nailbiter': ['{Wn} survive {Ln} by {m}', 'Photo finish: {Wn} edge {Ln}',
                  '{Wn} escape {Ln} in {ws}-{ls} thriller', 'Heartbreak for {Ln} in {m}-point loss'],
    'blowout': ['{Wn} bury {Ln} by {m}', '{Wn} hang {ws} on {Ln}', 'Rout: {Wn} roll past {Ln}',
                '{Ln} run over in {m}-point loss'],
    'shootout': ['{Wn} win {total}-point shootout with {Ln}', '{Wn} outgun {Ln}, {ws}-{ls}'],
    'ugly': ['{Wn} win ugly over {Ln}', '{Wn} grind past {Ln}, {ws}-{ls}'],
    'standard': ['{Wn} handle {Ln}, {ws}-{ls}', '{Wn} take care of business against {Ln}',
                 '{Wn} top {Ln} behind {ws}-point effort'],
    'title': ['{Wn} win the {year} championship', '{Wn} are your {year} champions',
              'Title time: {Wn} beat {Ln} for the crown'],
    'advance': ['{Wn} beat {Ln}, advance to the {next_round}', '{Wn} end {Ln}’s season',
                '{Wn} move on with {ws}-{ls} win over {Ln}'],
    'consolation': ['{Wn} beat {Ln} in consolation play'],
    'lastplace': ['{Ln} lose the last-place game, and the league', '{Ln} are the {year} league loser',
                  '{Wn} escape as {Ln} take the {year} loser title'],
    'ladder': ['{Wn} climb out of the loser-bracket cellar', '{Ln} sink deeper in the loser bracket',
               '{Wn} beat {Ln} in the loser bracket'],
    'tie': ['{Wn} and {Ln} play to a tie'],
}

LEAD = {
    'upset': [
        lambda c: f'{c.W} came into Week {c.week} as {c.spread}-point underdogs and left with a {c.ws}-{c.ls} win over {c.L}. The model gave them a {c.pwp} chance. So much for the model.',
        lambda c: f'Chalk? Not this week. {c.W} knocked off the favored {c.L} {c.ws}-{c.ls}, cashing {c.ml} moneyline tickets for anyone brave enough to back them.',
        lambda c: f'{c.L} were supposed to handle this one. Instead {c.W} put up {c.ws} points and pulled off one of the bigger upsets of the {c.year} season, winning by {c.m}.',
        lambda c: f'Nobody outside of {c.Wo}’s living room saw this coming. {c.W}, {c.spread}-point underdogs, beat {c.L} {c.ws}-{c.ls}.',
    ],
    'nailbiter': [
        lambda c: f'{c.W} beat {c.L} {c.ws}-{c.ls}. That’s a {c.m}-point margin, or roughly one bad decision at flex.',
        lambda c: f'It came down to the last snaps of the week, and {c.W} held on to edge {c.L} by {c.m}.',
        lambda c: f'{c.L} lost by {c.m} points. Somewhere on their bench is a player who outscored a starter, and {c.Lo} knows exactly who it is.',
        lambda c: f'Bring the antacids. {c.W} survived {c.L} {c.ws}-{c.ls} in one of the closest finishes of the season.',
    ],
    'blowout': [
        lambda c: f'This one was over early. {c.W} dropped {c.ws} on {c.L} and won by {c.m} in a game that never felt close.',
        lambda c: f'{c.W} turned Week {c.week} into a statement, routing {c.L} {c.ws}-{c.ls}.',
        lambda c: f'If {c.L} had a game plan, it didn’t survive the early window. {c.W} rolled, {c.ws}-{c.ls}.',
        lambda c: f'Mercy-rule requests were denied. {c.W} beat {c.L} by {c.m} points.',
    ],
    'shootout': [
        lambda c: f'Nobody played defense, and nobody minded. {c.W} outlasted {c.L} {c.ws}-{c.ls}, a combined {c.total} points.',
        lambda c: f'{c.L} scored {c.ls} and still lost. That’s how good {c.W} were this week, piling up {c.ws}.',
    ],
    'ugly': [
        lambda c: f'It wasn’t pretty, but it counts. {c.W} beat {c.L} {c.ws}-{c.ls} in a game neither side will put on the highlight reel.',
        lambda c: f'Call it a grind. {c.W} won with just {c.ws} points because {c.L} managed only {c.ls}.',
    ],
    'standard': [
        lambda c: f'{c.W} took care of business against {c.L}, winning {c.ws}-{c.ls}.',
        lambda c: f'{c.W} beat {c.L} {c.ws}-{c.ls}, winning by {c.m}.',
        lambda c: f'No drama here. {c.W} handled {c.L} by {c.m}, {c.ws}-{c.ls}.',
    ],
    'title': [
        lambda c: f'{c.W} are the {c.year} champions. They beat {c.L} {c.ws}-{c.ls} in the title game to finish the job.',
        lambda c: f'Confetti for {c.Wo}. {c.W} took down {c.L} {c.ws}-{c.ls} to win the {c.year} championship.',
    ],
    'advance': [
        lambda c: f'{c.W} are moving on. They beat {c.L} {c.ws}-{c.ls} in the {c.round} to reach the {c.next_round}.',
        lambda c: f'{c.L}’s season is over. {c.W} ended it {c.ws}-{c.ls} in the {c.round}.',
    ],
    'consolation': [lambda c: f'In consolation play, {c.W} beat {c.L} {c.ws}-{c.ls}.'],
    'lastplace': [
        lambda c: f'{c.L} are the {c.year} league loser. They lost the last-place game to {c.W}, {c.ws}-{c.ls}, and the punishment is theirs.',
        lambda c: f'It’s official: {c.Lo} owns the {c.year} league loser title after {c.L} fell to {c.W} {c.ws}-{c.ls} in the last-place game.',
    ],
    'ladder': [
        lambda c: f'{c.W} beat {c.L} {c.ws}-{c.ls} in the loser bracket. {c.ladder_note}',
        lambda c: f'Loser bracket, {c.round_label}: {c.W} {c.ws}, {c.L} {c.ls}. {c.ladder_note}',
    ],
    'tie': [lambda c: f'Nobody won. {c.W} and {c.L} finished tied at {c.ws}, which pleases exactly no one.'],
}

RECORD = [
    lambda c: f'With the win, {c.W} move to {c.recW}{c.streakW} and sit {c.rankW} in the standings. {c.L} fall to {c.recL}{c.streakL}.',
    lambda c: f'{c.W} are now {c.recW}{c.streakW}. {c.L}, at {c.recL}{c.streakL}, sit {c.rankL}.',
    lambda c: f'The result leaves {c.W} at {c.recW} ({c.rankW} place) and {c.L} at {c.recL} ({c.rankL}).',
]

KICKER = [
    lambda c: f'Sources say {c.Lo} spent Monday morning refreshing the waiver wire.',
    lambda c: f'{c.Wo} declined to comment, but the group chat has already seen the screenshot.',
    lambda c: f'{c.Lo} is reportedly “evaluating all options,” which in this league means a 2 a.m. trade offer.',
    lambda c: f'{c.Wo} was last seen updating the league message board with a single emoji.',
    None, None,
]


def game_ctx(L, H, S, g, before=None, after=None, clin=None):
    tie = g.winner == 0
    wid = g.home if tie else g.winner
    lid = g.other(wid)
    Wt, Lt = S.by_id[wid], S.by_id[lid]
    ws, ls = g.score_of(wid), g.score_of(lid)
    m = ws - ls
    Rpre = model.ratings(S, g.week - 1)
    informed = g.week > 1
    pw = model.win_prob(Rpre, wid, lid) if informed else 0.5
    Rw = model.ratings(S, g.week)
    week_scores = sorted((x for gg in S.week_games(g.week, True) for x in (gg.hs, gg.as_)), reverse=True)
    st = model.standings_map(S, min(g.week, S.reg_weeks))

    ladder_note, round_label = '', ''
    if g.playoff and g.tier == 'LOSERS_CONSOLATION_LADDER':
        lad = model.loser_ladder(S, model.bottom_teams(S))
        rnd = g.week - S.reg_weeks
        round_label = f'round {rnd}'
        if lad and lad.last_game is g:
            kind = 'lastplace'
        else:
            kind = 'ladder'
            ln, wn = esc(S.by_id[lid].name), esc(S.by_id[wid].name)
            if rnd == 1:
                ladder_note = f'{wn} move on to the winners’ game; {ln} drop to the losers’ game, one loss from the last-place game.'
            elif rnd == 2 and lad and any(lbl.startswith('Losers') and x is g for lbl, _, _, x in lad.rounds[1][1]):
                ladder_note = f'{ln} fall into the last-place game. {wn} are safe and play for 7th.'
            elif rnd == 2:
                ladder_note = f'{wn} play for 7th place; {ln} still have to survive the last-place game.'
            else:
                ladder_note = f'{wn} take 7th place.'
    if g.playoff and g.tier == 'LOSERS_CONSOLATION_LADDER':
        pass                                    # kind set above
    elif g.playoff:
        kind = ('title' if g.week - S.reg_weeks == S.rounds else 'advance') if g.tier == 'WINNERS_BRACKET' else 'consolation'
    elif tie:
        kind = 'tie'
    elif informed and pw < 0.4:
        kind = 'upset'
    elif m < 5:
        kind = 'nailbiter'
    elif m >= max(35, 1.4 * Rw.sd):
        kind = 'blowout'
    elif ls >= Rw.mean + 0.8 * Rw.sd:
        kind = 'shootout'
    elif ws <= Rw.mean - 0.3 * Rw.sd:
        kind = 'ugly'
    else:
        kind = 'standard'

    def next_game(tid):
        return next((x for x in S.games if x.involves(tid) and x.week > g.week), None)

    c = NS(S=S, g=g, H=H, kind=kind, week=g.week, year=S.year, Wt=Wt, Lt=Lt, tie=tie,
           W=tlink(Wt), L=tlink(Lt), Wn=esc(Wt.name), Ln=esc(Lt.name),
           Wo=esc(Wt.owner_first), Lo=esc(Lt.owner_first),
           ws=f1(ws), ls=f1(ls), wsv=ws, lsv=ls, m=f1(m), mv=m, total=f1(ws + ls),
           pw=pw, pwp=pct(pw), spread=f1(abs(half(Rpre.mu[wid] - Rpre.mu[lid]))) if informed else '0',
           ml=model.moneyline(pw), favored=pw >= 0.5 and informed,
           recW=rec_of(st[wid]), recL=rec_of(st[lid]), rankW=ordinal(st[wid].rank), rankL=ordinal(st[lid].rank),
           streakW=streak_txt(st[wid]), streakL=streak_txt(st[lid]),
           top=week_scores and ws == week_scores[0], low=week_scores and ls == week_scores[-1],
           beat=sum(1 for x in week_scores if x < ls) - 0, median=week_scores[len(week_scores) // 2] if week_scores else 0,
           round=S.round_name(g.week) if g.playoff else '', next_round=S.round_name(g.week + 1) if g.playoff else '',
           ladder_note=ladder_note, round_label=round_label,
           nextW=next_game(wid), nextL=next_game(lid), before=before, after=after, clin=clin)

    drama = {'upset': 40 + (0.5 - pw) * 150, 'nailbiter': 25 + (5 - m) * 5, 'blowout': 15 + m / 4,
             'shootout': 18, 'ugly': 8, 'standard': 5, 'title': 300, 'advance': 120,
             'consolation': 0, 'tie': 30, 'lastplace': 150, 'ladder': 12}[kind]
    if before and after and not g.playoff:
        drama += 60 * (abs(after.team[wid].playoff - before.team[wid].playoff)
                       + abs(after.team[lid].playoff - before.team[lid].playoff))
    c.drama = drama + (6 if c.top else 0)
    return c


def recap(c):
    key = (c.year, c.week, c.g.id)
    fields = dict(Wn=c.Wn, Ln=c.Ln, ws=c.ws, ls=c.ls, m=c.m, total=c.total, spread=c.spread,
                  year=c.year, next_round=c.next_round)
    headline = pick(HEAD[c.kind], 'h', *key).format(**fields)
    paras = []
    lead = pick(LEAD[c.kind], 'lead', *key)(c)
    if c.kind == 'upset' and c.mv < 5:
        lead += f' The margin was just {c.m}.'
    if c.kind in ('standard', 'blowout') and c.favored and float(c.spread) >= 1:
        lead += (f' As {c.spread}-point favorites, they covered with room to spare.' if c.mv > float(c.spread) + 10
                 else f' As {c.spread}-point favorites, they covered.' if c.mv > float(c.spread)
                 else f' They were {c.spread}-point favorites, though, so bettors laying the points are not thrilled.')
    paras.append(lead)

    if not c.g.playoff:
        paras.append(pick(RECORD, 'rec', *key)(c))

    notes = []
    if c.top:
        notes.append(f'{c.Wn}’s {c.ws} was the highest score in the league this week.')
    if c.low and not c.tie:
        notes.append(f'{c.Ln}’s {c.ls} was the lowest score of Week {c.week}.')
    elif not c.tie and c.lsv > c.median and c.beat >= 3:
        notes.append(f'Tough break for {c.Lo}: {c.ls} would have beaten {numword(c.beat)} of the '
                     f'other scores posted this week.')
    if not c.tie and c.wsv < c.median and c.kind != 'ugly':
        notes.append(f'{c.Wn} won despite scoring only {c.ws}, below the league’s weekly median. Sometimes the schedule is your friend.')
    sr = series_txt(c.H, c.Wt, c.Lt, upto=(c.year, c.week))
    if sr.n >= 3:
        lead_by = c.Wo if sr.w > sr.l else c.Lo
        if sr.w == sr.l:
            notes.append(f'The all-time series between {c.Wo} and {c.Lo} is now even at {sr.w}-{sr.l}.')
        else:
            notes.append(f'{lead_by} {"now leads" if sr.w > sr.l else "still leads"} the all-time series '
                         f'{max(sr.w, sr.l)}-{min(sr.w, sr.l)}.')
    if notes:
        paras.append(' '.join(notes[:2]))

    if c.before and c.after and not c.g.playoff:
        b1, a1 = c.before.team[c.Wt.id].playoff, c.after.team[c.Wt.id].playoff
        b2, a2 = c.before.team[c.Lt.id].playoff, c.after.team[c.Lt.id].playoff
        bits = []
        if c.clin and c.clin[c.Wt.id].clinched:
            bits.append(f'{c.Wn} have clinched a playoff spot.')
        if c.clin and c.clin[c.Lt.id].eliminated:
            bits.append(f'{c.Ln} have been eliminated from playoff contention.')
        moves = []
        if abs(a1 - b1) >= 0.03:
            moves.append(f'{c.Wn}’s playoff odds went from {pct(b1)} to '
                         f'{pct(a1, bool(c.clin and c.clin[c.Wt.id].clinched))}')
        if abs(a2 - b2) >= 0.03:
            moves.append(f'{c.Ln} {"went" if moves else "saw their playoff odds go"} from {pct(b2)} to '
                         f'{pct(a2, bool(c.clin and c.clin[c.Lt.id].eliminated))}')
        if moves:
            bits.insert(0, 'In our projections, ' + ', while '.join(moves) + '.')
        if bits:
            paras.append(' '.join(bits))

    if c.g.playoff:
        kick = None
    elif c.nextW and pick([True, False], 'nx', *key):
        opp = c.S.by_id[c.nextW.other(c.Wt.id)]
        kick = f'Next up for {c.W}: {tlink(opp)} in Week {c.nextW.week}.'
    else:
        k = pick(KICKER, 'kick', *key)
        kick = k(c) if k else None
    if kick:
        paras.append(kick)

    return finish(NS(headline=headline, paras=paras, byline=byline(*key), kind=c.kind, drama=c.drama,
                     week=c.week, year=c.year, game=c.g, ctx=c,
                     dek=f'Week {c.week} · {c.Wn} {c.ws}, {c.Ln} {c.ls}'))


def week_stories(L, H, S, week):
    """Recaps for every finished game of a week, most newsworthy first."""
    games = S.week_games(week, played=True)
    before = after = clin = None
    if week <= S.reg_weeks:
        before, after = model.sim_at(S, week - 1), model.sim_at(S, week)
        if week == S.latest_reg_week:
            clin = model.clinch(S)
    out = [recap(game_ctx(L, H, S, g, before, after, clin)) for g in games]
    return sorted(out, key=lambda s: -s.drama)


def week_awards(S, week):
    games = S.week_games(week, played=True)
    if not games:
        return []
    sides = [(g, t, g.score_of(t), g.score_of(g.other(t)), g.winner == t) for g in games for t in (g.home, g.away)]
    hi = max(sides, key=lambda s: s[2])
    lo = min(sides, key=lambda s: s[2])
    out = [('Team of the Week', S.by_id[hi[1]], f'{f1(hi[2])} points'),
           ('Dud of the Week', S.by_id[lo[1]], f'{f1(lo[2])} points')]
    losers = [s for s in sides if not s[4] and s[0].winner]
    winners = [s for s in sides if s[4]]
    if losers:
        bb = max(losers, key=lambda s: s[2])
        out.append(('Bad Beat', S.by_id[bb[1]], f'Lost with {f1(bb[2])}'))
    if winners:
        lw = min(winners, key=lambda s: s[2])
        out.append(('Lucky Win', S.by_id[lw[1]], f'Won with {f1(lw[2])}'))
        bl = max(winners, key=lambda s: s[2] - s[3])
        out.append(('Biggest Blowout', S.by_id[bl[1]], f'Won by {f1(bl[2] - bl[3])}'))
        cl = min(winners, key=lambda s: s[2] - s[3])
        out.append(('Closest Call', S.by_id[cl[1]], f'Won by {f1(cl[2] - cl[3])}'))
    return out


# ================================================================ previews

def preview(L, H, S, g, sim=None, clin=None, gotw=False):
    R = model.ratings(S)
    ln = model.line(R, g.home, g.away)
    A, B = S.by_id[g.home], S.by_id[g.away]
    F, D = S.by_id[ln.fav], S.by_id[ln.dog]
    st = model.standings_map(S, min(S.last_played_week, S.reg_weeks))
    key = ('pv', S.year, g.week, g.id)
    Fn, Dn, An, Bn = esc(F.name), esc(D.name), esc(A.name), esc(B.name)

    if gotw:
        headline = f'Game of the Week: {An} vs. {Bn}'
    elif ln.spread < 1:
        headline = f'{An} vs. {Bn} is a coin flip'
    else:
        headline = pick([f'{Fn} favored by {f1(ln.spread)} over {Dn}', f'Can {Dn} upset {Fn}?',
                         f'{An} vs. {Bn}: what to watch'], *key)

    paras = []
    if ln.spread < 1:
        paras.append(f'The books can’t separate these two: {tlink(F)} are favored by just {f1(ln.spread)} '
                     f'({ln.ml_fav}) over {tlink(D)} ({ln.ml_dog}). Over/under: {f1(ln.total)}.')
    else:
        paras.append(f'{tlink(F)} open as {f1(ln.spread)}-point favorites ({ln.ml_fav}) over {tlink(D)} '
                     f'({ln.ml_dog}). The over/under sits at {f1(ln.total)}, and the model gives {Fn} a '
                     f'{pct(ln.p_fav)} chance to win.')
    if S.last_played_week:
        ra, rb = st[A.id], st[B.id]
        paras.append(f'{tlink(A)} come in at {rec_of(ra)}{streak_txt(ra)}, averaging {f1(R.avg[A.id])} points a week '
                     f'({f1(R.recent[A.id])} over their last three). {tlink(B)} are {rec_of(rb)}{streak_txt(rb)} '
                     f'at {f1(R.avg[B.id])} per week.')

    sr = series_txt(H, A, B)
    if sr.n:
        last = sr.games[-1]
        lw = last.season.by_id[last.game.winner] if last.game.winner else None
        hi, lo = max(last.game.hs, last.game.as_), min(last.game.hs, last.game.as_)
        ao, bo = esc(A.owner_first), esc(B.owner_first)
        if sr.w == sr.l:
            s1 = f'{ao} and {bo} are dead even all-time at {sr.w}-{sr.l} across {sr.n} meetings.'
        else:
            leader = ao if sr.w > sr.l else bo
            s1 = f'{ao} and {bo} have met {numword(sr.n)} times, and {leader} holds a {max(sr.w, sr.l)}-{min(sr.w, sr.l)} edge.'
        s2 = (f' Last meeting: {last.year} Week {last.week}, {esc(lw.name)} won {f1(hi)}-{f1(lo)}.' if lw else '')
        this_year = [x for x in sr.games if x.year == S.year]
        if this_year and this_year[-1].game.winner:
            lg = this_year[-1]
            loser = lg.season.by_id[lg.game.other(lg.game.winner)]
            s2 += f' {esc(loser.name)} lost the first meeting this season, so revenge is on the table.'
        paras.append(s1 + s2)
    else:
        paras.append('This is the first time these two franchises have ever met.')

    if g.playoff:
        if g.tier == 'WINNERS_BRACKET':
            nr = S.round_name(g.week + 1)
            paras.append(f'Winner takes the {S.year} title.' if g.week - S.reg_weeks == S.rounds
                         else f'Win and advance to the {nr}. Lose and it’s wait-till-next-year.')
    elif sim and sim.next_week == g.week:
        bits = []
        for t in (A, B):
            o = sim.team[t.id]
            cl = clin[t.id] if clin else None
            if cl and cl.clinched:
                bits.append(f'{esc(t.name)} have already clinched a playoff spot'
                            + (', and a win locks up a first-round bye.' if cl.win_bye else '.'))
            elif cl and cl.eliminated:
                bits.append(f'{esc(t.name)} are already eliminated and playing for pride.')
            elif cl and cl.win_clinches:
                bits.append(f'{esc(t.name)} clinch a playoff spot with a win.')
            elif cl and cl.loss_eliminates:
                bits.append(f'{esc(t.name)} are eliminated with a loss.')
            elif o.if_win is not None:
                bits.append(f'A win would put {esc(t.name)}’s playoff odds at {pct(o.if_win)}; '
                            f'a loss drops them to {pct(o.if_loss)}.')
        if bits:
            paras.append('Stakes: ' + ' '.join(bits))

    paras.append(f'Projected score: {Fn} {round(max(ln.proj_home, ln.proj_away))}, '
                 f'{Dn} {round(min(ln.proj_home, ln.proj_away))}.')
    return finish(NS(headline=headline, paras=paras, byline=byline(*key), line=ln, game=g, gotw=gotw,
                     dek=f'Week {g.week} preview · {Fn} −{f1(ln.spread)}'))


def leverage(sim, g):
    if not sim or sim.next_week != g.week:
        return 0
    tot = 0
    for t in (g.home, g.away):
        o = sim.team[t]
        if o.if_win is not None and o.if_loss is not None:
            tot += o.if_win - o.if_loss
    return tot


def week_previews(L, H, S, week, sim=None, clin=None):
    games = S.week_games(week, played=False)
    if not games:
        return []
    R = model.ratings(S)
    score = {g.id: leverage(sim, g) + (1 - abs(model.win_prob(R, g.home, g.away) - 0.5)) * 0.2 for g in games}
    games = sorted(games, key=lambda g: -score[g.id])
    return [preview(L, H, S, g, sim, clin, gotw=(i == 0 and len(games) > 1)) for i, g in enumerate(games)]


# ================================================================ power rankings

def pr_blurb(S, x, prev_rank, sim, H):
    r, t = x.row, x.team
    key = ('pr', S.year, S.last_played_week, t.id)
    n = len(S.teams)
    move = (prev_rank - x.rank) if prev_rank else 0
    rec = rec_of(r)
    name = tlink(t)
    p = sim.team[t.id] if sim else None
    odds = f' Playoff odds: {pct(p.playoff)}.' if p and not S.reg_done else ''
    if not r.gp:
        return pick([f'{name} start the season with a projected rating of {f1(x.mu)} points per week.',
                     f'Clean slate for {name}. {esc(t.owner_first)} says this is the year.'], *key)
    if x.rank == 1:
        return pick([f'The team to beat. {name} are {rec} with {f1(r.pf)} points scored, and the model still likes them more than anyone.',
                     f'{name} keep the top spot at {rec}. Their {f1(x.recent)}-point average over the last three weeks says they aren’t slowing down.',
                     f'Number one with a bullet. {name} ({rec}) are the class of the league until somebody proves otherwise.'], *key) + odds
    if move >= 2:
        return pick([f'Up {numword(move)} spots. {name} ({rec}) have averaged {f1(x.recent)} over their last three, and it shows.',
                     f'The biggest climbers this week: {name} jump {numword(move)} places to {ordinal(x.rank)}.'], *key) + odds
    if move <= -2:
        return pick([f'Down {numword(-move)} spots. {name} ({rec}) have some explaining to do after averaging {f1(x.recent)} lately.',
                     f'{name} slide {numword(-move)} places. At {rec}, the margin for error is shrinking.'], *key) + odds
    if r.streak.kind == 'W' and r.streak.n >= 3:
        return f'{name} have won {numword(r.streak.n)} straight and are {rec}. Nobody wants to see them right now.' + odds
    if r.streak.kind == 'L' and r.streak.n >= 3:
        return f'{numword(r.streak.n).capitalize()} straight losses for {name}, now {rec}. Somebody check on {esc(t.owner_first)}.' + odds
    if r.luck >= 1.5:
        return f'{name} are {rec}, but their all-play record says they’ve won about {numword(round(r.luck))} more games than they should have. Enjoy it while it lasts.' + odds
    if r.luck <= -1.5:
        return f'Nobody has been unluckier than {name}. They’re {rec}, yet the all-play record says they should have about {numword(round(-r.luck))} more wins.' + odds
    if x.recent >= x.mu + 12:
        return f'{name} ({rec}) are heating up, averaging {f1(x.recent)} over the last three weeks.' + odds
    if x.recent <= x.mu - 12:
        return f'{name} ({rec}) have cooled off, averaging just {f1(x.recent)} over the last three weeks.' + odds
    if x.rank <= n // 3:
        return pick([f'{name} ({rec}) remain firmly in the top tier.', f'Steady as ever: {name} are {rec} and right where they want to be.'], *key) + odds
    if x.rank <= 2 * n // 3:
        return pick([f'{name} ({rec}) are stuck in the middle, good enough to hang around and not much more.',
                     f'At {rec}, {name} are the definition of a coin flip each week.'], *key) + odds
    return pick([f'{name} ({rec}) are running out of weeks.', f'It’s been a long year for {name} at {rec}.',
                 f'{name} sit {ordinal(x.rank)} at {rec}. The draft lottery talk has started.'], *key) + odds


# ================================================================ storylines

def storylines(L, H, S, sim, clin):
    st = model.standings(S, min(S.last_played_week, S.reg_weeks))
    R = model.ratings(S)
    cards = []

    def card(kicker, title, body, team=None):
        cards.append(NS(kicker=kicker, title=polish(title), body=polish(body), team=team))

    played = S.last_played_week > 0
    if played:
        hot = max(st, key=lambda r: r.streak.n if r.streak.kind == 'W' else 0)
        if hot.streak.kind == 'W' and hot.streak.n >= 3:
            start = hot.weeks[-hot.streak.n]
            card('Hot streak', f'{esc(hot.team.name)} have won {numword(hot.streak.n)} straight',
                 f'{tlink(hot.team)} have won every game since Week {start}. They’re {rec_of(hot)} and '
                 f'averaging {f1(R.recent[hot.id])} points over their last three games.', hot.team)
        cold = max(st, key=lambda r: r.streak.n if r.streak.kind == 'L' else 0)
        if cold.streak.kind == 'L' and cold.streak.n >= 3:
            card('Free fall', f'{esc(cold.team.name)} have lost {numword(cold.streak.n)} in a row',
                 f'{tlink(cold.team)} are {rec_of(cold)}. ' +
                 (f'Their playoff odds are down to {pct(sim.team[cold.id].playoff, clin[cold.id].eliminated)}.'
                  if sim and not S.reg_done else 'The offseason can’t come soon enough.'), cold.team)

    if sim and not S.complete and S.next_week:
        fav = max(S.teams, key=lambda t: sim.team[t.id].title)
        p = sim.team[fav.id].title
        card('Title favorite', f'{esc(fav.name)} are the team to beat',
             f'{tlink(fav)} win the championship in {pct(p)} of our {sim.n:,} simulations '
             f'({model.moneyline(p)} to win it all). ' +
             (f'Their rating of {f1(R.mu[fav.id])} points per week is the best in the league.'
              if R.mu[fav.id] == max(R.mu.values()) else
              f'Their rating of {f1(R.mu[fav.id])} points per week ranks '
              f'{ordinal(sorted(R.mu.values(), reverse=True).index(R.mu[fav.id]) + 1)} in the league.'), fav)

    if sim and not S.reg_done and played:
        bubble = sorted([t for t in S.teams if 0.15 <= sim.team[t.id].playoff <= 0.85 and not clin[t.id].clinched],
                        key=lambda t: -sim.team[t.id].playoff)
        if bubble:
            spots_left = S.playoff_teams - sum(1 for t in S.teams if clin[t.id].clinched)
            names = ', '.join(f'{tlink(t)} ({pct(sim.team[t.id].playoff)})' for t in bubble)
            card('Bubble watch', f'{numword(len(bubble)).capitalize()} teams, {numword(max(spots_left, 0))} open spots',
                 f'With {numword(S.reg_weeks - S.latest_reg_week)} weeks left, the race is between {names}.')

    if played:
        lucky = max(st, key=lambda r: r.luck)
        if lucky.luck >= 1.5:
            card('Living right', f'{esc(lucky.team.name)} are winning more than they’re scoring',
                 f'{tlink(lucky.team)} are {rec_of(lucky)}, but their all-play record ({lucky.ap_w}-{lucky.ap_l}) '
                 f'says a typical schedule would have them at about {f1(lucky.xw)} wins. That’s '
                 f'{f1(lucky.luck)} wins of pure good fortune.', lucky.team)
        unlucky = min(st, key=lambda r: r.luck)
        if unlucky.luck <= -1.5:
            pa_lead = max(st, key=lambda r: r.pa).id == unlucky.id
            card('Snakebitten', f'Nobody has had worse luck than {esc(unlucky.team.name)}',
                 f'{tlink(unlucky.team)} are {rec_of(unlucky)} despite scoring {f1(unlucky.pf)} points. '
                 f'Their all-play record ({unlucky.ap_w}-{unlucky.ap_l}) suggests they should have about '
                 f'{f1(unlucky.xw)} wins.' + (' They’ve also had more points scored against them than anyone.'
                                             if pa_lead else ''), unlucky.team)
        leader = max(st, key=lambda r: r.pf)
        if leader.rank > 1:
            card('Points machine', f'{esc(leader.team.name)} lead the league in scoring',
                 f'{tlink(leader.team)} have put up {f1(leader.pf)} points, most in the league, yet sit '
                 f'{ordinal(leader.rank)} in the standings at {rec_of(leader)}.', leader.team)

    prev = L.seasons[-2] if len(L.seasons) > 1 else None
    if prev and prev.complete and S is L.current:
        champ_prev = prev.by_id[prev.champion]
        now = next((t for t in S.teams if t.owner_id == champ_prev.owner_id), None)
        if now:
            r = model.standings_map(S, min(S.last_played_week, S.reg_weeks))[now.id]
            body = (f'{esc(now.owner_first)} won it all in {prev.year}. This year {tlink(now)} are {rec_of(r)}'
                    if played else f'{esc(now.owner_first)} won it all in {prev.year} and starts the defense with {tlink(now)}')
            if sim and not S.complete:
                body += f', with {pct(sim.team[now.id].title)} odds to repeat.'
            else:
                body += '.'
            card('Defending champs', f'How are the {prev.year} champs holding up?', body, now)

    droughts = [o for o in H.owners.values() if not o.titles and any(s.year == S.year for s in o.seasons)]
    if droughts and len(L.seasons) >= 3:
        d = max(droughts, key=lambda o: (o.drought, -o.pct))
        if d.drought >= 3:
            t = next(s.team for s in d.seasons if s.year == S.year)
            out = clin and clin.get(t.id) and clin[t.id].eliminated
            card('Still waiting', f'{esc(d.first)} is {numword(d.drought)} seasons into a title drought',
                 f'{esc(d.name)} has never won the league, with a {record(d.w, d.l, d.t)} all-time record and '
                 f'{plural(d.playoffs, "playoff trip")}. ' +
                 (f'It won’t end this year: {tlink(t)} are already eliminated.' if out
                  else f'Can {tlink(t)} finally end it?'), t)

    if sim and sim.next_games:
        best, score = None, -1
        for g in sim.next_games:
            A, B = S.by_id[g.home], S.by_id[g.away]
            sr = series_txt(H, A, B)
            this_year = [x for x in sr.games if x.year == S.year]
            sc = sr.n + (5 if this_year else 0) - abs(sr.w - sr.l)
            if sc > score:
                best, score = (g, A, B, sr, this_year), sc
        if best and best[3].n >= 2:
            g, A, B, sr, this_year = best
            body = (f'{esc(A.owner_first)} and {esc(B.owner_first)} meet again in Week {g.week}. All-time: '
                    f'{esc(A.owner_first)} {sr.w}, {esc(B.owner_first)} {sr.l}' + (f', {sr.t} tie' if sr.t else '') + '.')
            if this_year and this_year[-1].game.winner:
                lg = this_year[-1]
                winner = lg.season.by_id[lg.game.winner]
                body += f' {tlink(winner)} won the first meeting this season in Week {lg.week}.'
            card('Revenge game' if this_year else 'Rivalry week', f'{esc(A.name)} vs. {esc(B.name)}, round {sr.n + 1}', body)

    if sim and not S.complete and played and sim.has_ladder:
        b = max(S.teams, key=lambda t: sim.team[t.id].loser)
        p = sim.team[b.id].loser
        others = [t for t in sorted(S.teams, key=lambda t: -sim.team[t.id].loser) if t.id != b.id
                  and sim.team[t.id].loser >= 0.05][:2]
        card('Race to the bottom', f'{esc(b.name)} are the favorite to lose the league',
             f'{tlink(b)} lose the last-place game in {pct(p)} of simulations ({model.moneyline(p)}). '
             + (f'Also in the danger zone: ' + ' and '.join(f'{tlink(t)} ({pct(sim.team[t.id].loser)})' for t in others) + '. '
                if others else '') + 'The punishment committee has been notified.', b)
    elif sim and not S.reg_done and played:
        b = max(S.teams, key=lambda t: sim.team[t.id].last)
        card('Race to the bottom', f'{esc(b.name)} are the favorite for last place',
             f'{tlink(b)} finish last in {pct(sim.team[b.id].last)} of simulations. The punishment committee '
             f'has been notified.', b)
    return cards


# ================================================================ season story

def season_story(L, H, S):
    if not S.complete:
        return None
    C = S.by_id[S.champion]
    RU = S.by_id.get(S.runner_up)
    st = model.standings(S)
    crow = model.standings_map(S)[C.id]
    key = ('season', S.year)
    path = []
    for g in sorted((g for g in S.games if g.playoff and g.tier == 'WINNERS_BRACKET' and g.played and g.involves(C.id)),
                    key=lambda g: g.week):
        opp = S.by_id[g.other(C.id)]
        rn = S.round_name(g.week)
        path.append(f'{tlink(opp)} {f1(g.score_of(C.id))}-{f1(g.score_of(opp.id))} in the '
                    f'{"title game" if rn == "championship" else rn}')
    seed = C.seed or crow.rank
    headline = pick([f'{esc(C.name)} win the {S.year} title', f'{esc(C.name)} are {S.year} champions',
                     f'{esc(C.owner_first)} lifts the {S.year} trophy'], *key)
    o = H.owners[C.owner_id]
    nth = sorted(o.titles).index(S.year) + 1
    paras = [f'{tlink(C)} are the {S.year} champions. {esc(C.owner)} finished the regular season {rec_of(crow)} '
             f'as the {ordinal(seed)} seed, then beat ' + (', '.join(path[:-1]) + ', and ' + path[-1] if len(path) > 1
                                                          else (path[0] if path else 'everybody')) + '.']
    paras.append(f'It’s {esc(C.owner_first)}’s first championship.' if nth == 1
                 else f'It’s championship number {numword(nth)} for {esc(C.owner_first)}.')
    best = st[0]
    extra = []
    if best.id != C.id:
        extra.append(f'{tlink(best.team)} had the best regular season at {rec_of(best)} but couldn’t finish the job.')
    top = max(st, key=lambda r: r.pf)
    extra.append(f'{tlink(top.team)} led the league with {f1(top.pf)} points.')
    lost = model.league_loser(S)
    lad = model.loser_ladder(S, model.bottom_teams(S)) if lost else None
    g6 = lad.last_game if lad else None
    if lost and g6 and g6.involves(lost.id):
        opp = S.by_id[g6.other(lost.id)]
        extra.append(f'At the other end, {tlink(lost)} lost the last-place game to {tlink(opp)}, '
                     f'{f1(g6.score_of(lost.id))}-{f1(g6.score_of(opp.id))}, and are the {S.year} league loser.')
    elif lost:
        extra.append(f'At the other end, {tlink(lost)} are the {S.year} league loser.')
    else:
        extra.append(f'At the other end, {tlink(st[-1].team)} finished last at {rec_of(st[-1])}.')
    paras.append(' '.join(extra))
    if RU:
        paras.append(f'{tlink(RU)} were the runners-up.')
    return finish(NS(headline=headline, paras=paras, byline=byline(*key), dek=f'{S.year} season in review', team=C))
