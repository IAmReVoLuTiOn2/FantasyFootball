"""All-time franchise records, head-to-head series, champions and the record book.

Franchises are tracked by ESPN owner id, so team renames don't break history."""
from types import SimpleNamespace as NS

from . import model


def build(L):
    owners = {}
    games = []

    def owner_of(team):
        o = owners.get(team.owner_id)
        if not o:
            o = owners[team.owner_id] = NS(
                id=team.owner_id, name=team.owner, first=team.owner_first, team=team, seasons=[],
                w=0, l=0, t=0, pf=0.0, pa=0.0, pw=0, pl=0, titles=[], runner_ups=[], playoffs=0,
                last_places=[], reg_titles=[], loser_years=[])
        o.name, o.first, o.team = team.owner, team.owner_first, team   # latest wins
        return o

    for S in L.seasons:
        st = model.standings(S)
        spots = S.playoff_teams
        for r in st:
            o = owner_of(r.team)
            seed = r.team.seed if S.reg_done and r.team.seed else (r.rank if S.reg_done else None)
            made = seed is not None and seed <= spots
            lost = model.league_loser(S)
            o.seasons.append(NS(year=S.year, team=r.team, row=r, seed=seed, made_playoffs=made,
                                finish=r.team.final_rank if S.complete else None,
                                champ=S.champion == r.id, runner=S.runner_up == r.id,
                                loser=bool(lost and lost.id == r.id), season=S))
            o.w += r.w; o.l += r.l; o.t += r.t; o.pf += r.pf; o.pa += r.pa
            if made:
                o.playoffs += 1
        if S.complete:
            owner_of(S.by_id[S.champion]).titles.append(S.year)
            if S.runner_up:
                owner_of(S.by_id[S.runner_up]).runner_ups.append(S.year)
            owner_of(st[-1].team).last_places.append(S.year)
        lost = model.league_loser(S)
        if lost:
            owner_of(lost).loser_years.append(S.year)
        if S.reg_done:
            owner_of(st[0].team).reg_titles.append(S.year)
        for g in S.games:
            if not g.played:
                continue
            ht, at = S.by_id[g.home], S.by_id[g.away]
            games.append(NS(year=S.year, week=g.week, game=g, season=S, home=ht, away=at,
                            playoff=g.playoff, bracket=g.playoff and g.tier == 'WINNERS_BRACKET'))
            if g.playoff and g.tier == 'WINNERS_BRACKET' and g.winner:
                owner_of(S.by_id[g.winner]).pw += 1
                owner_of(S.by_id[g.other(g.winner)]).pl += 1

    for o in owners.values():
        gp = o.w + o.l + o.t
        o.gp = gp
        o.pct = (o.w + 0.5 * o.t) / gp if gp else 0.0
        o.ppg = o.pf / gp if gp else 0.0
        done = [s for s in o.seasons if s.finish]
        o.avg_finish = sum(s.finish for s in done) / len(done) if done else None
        o.best_finish = min((s.finish for s in done), default=None)
        last_title = max(o.titles) if o.titles else None
        o.drought = sum(1 for s in o.seasons if s.season.complete and (last_title is None or s.year > last_title))

    # head to head, from each owner's point of view (all games incl. playoffs)
    h2h = {}
    for x in games:
        g = x.game
        for me, opp in ((x.home, x.away), (x.away, x.home)):
            rec = h2h.setdefault((me.owner_id, opp.owner_id), NS(w=0, l=0, t=0, games=[]))
            if g.winner == me.id:
                rec.w += 1
            elif g.winner == opp.id:
                rec.l += 1
            else:
                rec.t += 1
            rec.games.append(x)

    # win streaks across seasons, chronological
    streaks = []
    by_owner = {}
    for x in sorted(games, key=lambda x: (x.year, x.week)):
        for t in (x.home, x.away):
            by_owner.setdefault(t.owner_id, []).append((x, x.game.winner == t.id, t))
    for oid, lst in by_owner.items():
        run = []
        for item in lst + [(None, False, None)]:
            if item[1]:
                run.append(item)
            else:
                if len(run) >= 3:
                    streaks.append(NS(owner=owners[oid], n=len(run), start=run[0][0], end=run[-1][0],
                                      active=item[0] is None, team=run[-1][2]))
                run = []

    def side(x, t):
        g = x.game
        opp = x.away if t is x.home else x.home
        return NS(x=x, team=t, opp=opp, score=g.score_of(t.id), opp_score=g.score_of(opp.id),
                  owner=owners[t.owner_id])

    # single-game records only count one-week matchups (a two-week final would swamp them)
    sides = [side(x, t) for x in games if x.season.weeks_in(x.week) == 1 for t in (x.home, x.away)]
    wins = [s for s in sides if s.x.game.winner == s.team.id]
    season_rows = [NS(owner=owners[r.team.owner_id], team=r.team, year=S.year, row=r)
                   for S in L.seasons for r in model.standings(S) if r.gp]
    records = NS(
        high=sorted(sides, key=lambda s: -s.score)[:5],
        low=sorted(sides, key=lambda s: s.score)[:5],
        blowouts=sorted(wins, key=lambda s: -(s.score - s.opp_score))[:5],
        closest=sorted(wins, key=lambda s: s.score - s.opp_score)[:5],
        season_pf=sorted(season_rows, key=lambda s: -s.row.pf)[:5],
        best_records=sorted(season_rows, key=lambda s: (-s.row.pct, -s.row.pf))[:5],
        streaks=sorted(streaks, key=lambda s: -s.n)[:5],
    )

    champions = []
    for S in reversed(L.seasons):
        if S.complete:
            c = S.by_id[S.champion]
            ru = S.by_id.get(S.runner_up)
            tg = next((g for g in S.games if g.played and g.playoff and g.tier == 'WINNERS_BRACKET'
                       and g.week == S.reg_weeks + S.rounds and g.involves(c.id)), None)
            champions.append(NS(year=S.year, team=c, owner=owners[c.owner_id], runner=ru,
                                runner_owner=owners[ru.owner_id] if ru else None, game=tg, season=S))

    losers = []
    for S in reversed(L.seasons):
        lost = model.league_loser(S)
        if not lost:
            continue
        lad = model.loser_ladder(S, model.bottom_teams(S))
        game = lad.last_game if lad else None
        opp = S.by_id[game.other(lost.id)] if game and game.involves(lost.id) else None
        losers.append(NS(year=S.year, team=lost, owner=owners[lost.owner_id], opp=opp, game=game, season=S))

    ranked = sorted(owners.values(), key=lambda o: (-len(o.titles), -o.pct))
    return NS(owners=owners, ranked=ranked, h2h=h2h, games=games, records=records,
              champions=champions, losers=losers, streaks=streaks)


def series(H, a_owner, b_owner):
    return H.h2h.get((a_owner, b_owner)) or NS(w=0, l=0, t=0, games=[])
