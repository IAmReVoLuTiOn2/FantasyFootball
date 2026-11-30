"""Live, mid-week view: in-progress scores, live win probabilities and odds updated for the week so far."""
import copy
import dataclasses
import datetime
import math

from . import espn, model, stories
from .util import badge, phi, team_href

BENCH_SLOTS = {20, 21}       # bench, IR
LIVE_SIMS = 10000


def _players_left(side, scoring_period):
    """Starters projected to play who have no actual stats yet."""
    entries = ((side.get('rosterForCurrentScoringPeriod') or {}).get('entries')) or []
    if not entries:
        return None
    left = 0
    for e in entries:
        if e.get('lineupSlotId') in BENCH_SLOTS:
            continue
        stats = ((e.get('playerPoolEntry') or {}).get('player') or {}).get('stats') or []
        proj = [s for s in stats if s.get('statSourceId') == 1 and (scoring_period is None or s.get('scoringPeriodId') == scoring_period)]
        actual = [s for s in stats if s.get('statSourceId') == 0 and (scoring_period is None or s.get('scoringPeriodId') == scoring_period)]
        if proj and (proj[0].get('appliedTotal') or 0) > 0 and not actual:
            left += 1
    return left


def live_games(raw, S):
    """In-progress (or not yet started) games of the current matchup period, with live numbers."""
    week = (raw.get('status') or {}).get('currentMatchupPeriod') or S.next_week
    period = raw.get('scoringPeriodId')
    R = model.ratings(S)
    out = []
    for g in raw.get('schedule') or []:
        if g.get('matchupPeriodId') != week or not g.get('home') or not g.get('away'):
            continue
        h, a = g['home'], g['away']
        if h.get('teamId') not in S.by_id or a.get('teamId') not in S.by_id:
            continue
        final = (g.get('winner') or 'UNDECIDED') != 'UNDECIDED'
        sides = []
        for side in (h, a):
            tid = side['teamId']
            pts = side.get('totalPointsLive')
            if pts is None:
                pts = side.get('totalPoints') or 0.0
            proj = side.get('totalProjectedPointsLive')
            if proj is None:
                proj = pts + (0 if final else R.mu[tid])
            remaining = max(0.0, proj - pts) if not final else 0.0
            # spread of what's still to come: a full week's spread scaled by how much is left to score
            sd = R.sd * math.sqrt(remaining / R.mean) if remaining > 0.05 and R.mean > 0 else 0.0
            sides.append(dict(id=tid, pts=round(pts, 2), proj=round(max(proj, pts), 2), sd=sd, remaining=remaining,
                              left=_players_left(side, period), espn_p=side.get('winProbability')))
        hs, as_ = sides
        spread = math.hypot(hs['sd'], as_['sd'])
        diff = hs['proj'] - as_['proj']
        if final or spread == 0:
            p_home = 1.0 if diff > 0 else 0.0 if diff < 0 else 0.5
        else:
            p_home = phi(diff / spread)
        p_pre = model.win_prob(R, hs['id'], as_['id'])
        started = hs['pts'] > 0 or as_['pts'] > 0
        status = 'final' if final else ('live' if started else 'pre')
        if status == 'pre':        # nothing scored yet: use the pre-week line
            p_home = p_pre
            hs['sd'] = as_['sd'] = R.sd
            hs['proj'], as_['proj'] = round(R.mu[hs['id']], 1), round(R.mu[as_['id']], 1)
        out.append(dict(id=g.get('id'), week=week, playoff=week > S.reg_weeks, status=status,
                        home=hs, away=as_, p_home=p_home, p_home_pre=p_pre))
    return week, out


def _if_ends_now(S, games):
    """Season copy in which every live game finishes with today's leader winning."""
    lead = {}
    for g in games:
        if g['status'] == 'live':
            h, a = g['home'], g['away']
            lead[frozenset((h['id'], a['id']))] = (h['id'] if h['pts'] >= a['pts'] else a['id'], h, a)
    if not lead:
        return None
    S2 = copy.copy(S)
    new_games = []
    for x in S.games:
        k = frozenset((x.home, x.away))
        if not x.played and x.week == games[0]['week'] and k in lead:
            win, h, a = lead[k]
            pts = {h['id']: h['pts'], a['id']: a['pts']}
            x = dataclasses.replace(x, played=True, winner=win, hs=pts[x.home], as_=pts[x.away])
        new_games.append(x)
    S2.games = new_games
    S2.last_played_week = max(S.last_played_week, games[0]['week'])
    S2.reg_done = all(g.played for g in new_games if not g.playoff)
    unplayed = [g.week for g in new_games if not g.played]
    S2.next_week = min(unplayed) if unplayed else None
    return S2


def payload(raw, S):
    week, games = live_games(raw, S)
    teams = {t.id: dict(id=t.id, name=t.name, abbrev=t.abbrev, href=team_href(t), badge=badge(t, 'sm'),
                        owner=t.owner) for t in S.teams}
    st = model.standings_map(S)
    for tid, t in teams.items():
        t['record'] = stories.rec_of(st[tid])

    pre = model.simulate(S)
    live_key = tuple(sorted(((g['week'], side['id']), (side['proj'], side['sd']))
                            for g in games for side in (g['home'], g['away'])))
    now = model.simulate(S, live=live_key)

    clin_pre = model.clinch(S)
    ends = None
    S2 = _if_ends_now(S, games)
    if S2 is not None and not S.reg_done:
        c2 = model.clinch(S2)
        ends = dict(clinch=[t for t in teams if c2[t].clinched and not clin_pre[t].clinched],
                    bye=[t for t in teams if c2[t].bye and not clin_pre[t].bye],
                    elim=[t for t in teams if c2[t].eliminated and not clin_pre[t].eliminated],
                    standings=[r.id for r in model.standings(S2)][:S.playoff_teams])

    odds = []
    for t in S.teams:
        a, b = pre.team[t.id], now.team[t.id]
        c = clin_pre[t.id]
        odds.append(dict(id=t.id, pre=dict(po=a.playoff, bye=a.bye, title=a.title, loser=a.loser),
                         now=dict(po=b.playoff, bye=b.bye, title=b.title, loser=b.loser),
                         clinched=c.clinched, eliminated=c.eliminated))
    odds.sort(key=lambda o: (-o['now']['po'], -o['now']['title']))
    return dict(
        updated=datetime.datetime.now().strftime('%I:%M:%S %p').lstrip('0'),
        updated_iso=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        league=S.name, year=S.year, week=week,
        label=(f'Week {week}' if week <= S.reg_weeks else S.round_name(week).capitalize()),
        playoff_week=week > S.reg_weeks, reg_done=S.reg_done, spots=S.playoff_teams, byes=pre.byes,
        teams=teams, games=games, odds=odds, ends_now=ends,
        any_live=any(g['status'] != 'final' for g in games))


def build(raws):
    """raws: {year: raw}. Returns the live payload for the latest season."""
    year = max(raws)
    S = espn.normalize(raws[year])
    return payload(raws[year], S)
