"""Renders the league network as a folder of static HTML pages."""
import datetime
import os
import shutil
from types import SimpleNamespace as NS

from . import history, model, stories
from .util import (badge, esc, f1, f2, ordinal, pct, record, signed_pct, slug, team_href, tlink)

HERE = os.path.dirname(__file__)
TBD = object()


# ================================================================ building blocks

def layout(ctx, title, body, active=''):
    L, S = ctx.L, ctx.S
    week_href = f'week-{ctx.focus_week}.html' if ctx.focus_week else 'index.html'
    nav = [('index.html', 'Home', 'home'), ('live.html', 'Live', 'live'), (week_href, 'Scores', 'week'),
           ('standings.html', 'Standings', 'standings'),
           ('rankings.html', 'Power Rankings', 'rankings'), ('odds.html', 'Odds', 'odds'),
           ('playoffs.html', 'Playoff Picture', 'playoffs'), ('machine.html', 'Playoff Machine', 'machine'),
           ('history.html', 'History', 'history')]
    links = ''.join(f'<a href="{h}"{" class=on" if k == active else ""}>{t}</a>' for h, t, k in nav)
    initials = ''.join(w[0] for w in L.name.split() if w[:1].isalnum())[:3].upper() or 'FF'
    status = (f'{S.year} season · complete' if S.complete else
              f'{S.year} season · {"playoffs" if S.reg_done else "Week " + str(S.next_week or S.last_played_week)}')
    banner = ('<div class="sample-banner">Sample league with made-up teams. Run <code>update.bat</code> after setting up '
              '<code>config.json</code> to load your ESPN league.</div>') if L.sample else ''
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{esc(title)} · {esc(L.name)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css">
</head>
<body>
{banner}
<header class="mast"><div class="wrap mast-in">
  <a class="brand" href="index.html"><span class="brand-mark">{esc(initials)}</span>
  <span class="brand-txt"><b>{esc(L.name)}</b><small>League Network</small></span></a>
  <div class="mast-meta">{status}</div>
</div></header>
<nav class="nav"><div class="wrap nav-in">{links}</div></nav>
<script>(function(){{var n=document.querySelector('.nav-in'),a=n&&n.querySelector('a.on');if(a&&a.offsetLeft+a.offsetWidth>n.clientWidth-32)n.scrollLeft=a.offsetLeft-16;}})();</script>
{ctx.ticker}
<main class="wrap">
{body}
</main>
<footer class="foot"><div class="wrap">Built {ctx.built} from ESPN fantasy data. Odds, projections and quotes are for entertainment only.</div></footer>
</body>
</html>'''


def ticker(ctx):
    S = ctx.S
    items = []
    if S.last_played_week:
        items.append(f'<span class="tk-label">{_week_label(S, S.last_played_week)} final</span>')
        for g in S.week_games(S.last_played_week, True):
            h, a = S.by_id[g.home], S.by_id[g.away]
            items.append(f'<a class="tk" href="week-{g.week}.html#g{g.id}">'
                         f'<span class="{"w" if g.winner == a.id else ""}">{esc(a.abbrev)} {f1(g.as_)}</span>'
                         f'<span class="{"w" if g.winner == h.id else ""}">{esc(h.abbrev)} {f1(g.hs)}</span></a>')
    if S.next_week:
        R = model.ratings(S)
        items.append(f'<span class="tk-label">{_week_label(S, S.next_week)} lines</span>')
        for g in S.week_games(S.next_week, False):
            ln = model.line(R, g.home, g.away)
            items.append(f'<a class="tk" href="week-{g.week}.html#g{g.id}"><span>{esc(S.by_id[g.away].abbrev)} @ '
                         f'{esc(S.by_id[g.home].abbrev)}</span><span class="dim">{esc(S.by_id[ln.fav].abbrev)} '
                         f'−{f1(ln.spread)}</span></a>')
    return f'<div class="ticker"><div class="wrap ticker-in">{"".join(items)}</div></div>' if items else ''


def _week_label(S, week):
    return f'Week {week}' if week <= S.reg_weeks else S.round_name(week).capitalize()


def team_cell(t, sub=True):
    owner = f'<small>{esc(t.owner)}</small>' if sub else ''
    return f'<div class="tcell">{badge(t)}<div>{tlink(t)}{owner}</div></div>'


def article(story, anchor='', lead=False):
    paras = ''.join(f'<p>{p}</p>' for p in story.paras)
    tag = 'h1' if lead else 'h2'
    aid = f' id="{anchor}"' if anchor else ''
    return (f'<article class="story{" lead" if lead else ""}"{aid}><div class="dek">{story.dek}</div>'
            f'<{tag}>{story.headline}</{tag}><div class="byline">By {esc(story.byline)}</div>'
            f'<div class="body">{paras}</div></article>')


def scorebox(S, g, recap=True):
    rows = ''
    for tid in (g.away, g.home):
        t = S.by_id[tid]
        win = g.played and g.winner == tid
        score = f1(g.score_of(tid)) if g.played else ''
        rows += (f'<div class="sb-row{" win" if win else ""}">{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a>'
                 f'<b>{score}</b></div>')
    link = f'<a class="sb-link" href="#g{g.id}">Recap ↓</a>' if recap else ''
    return f'<div class="sb">{rows}{link}</div>'


def bar(p, cls=''):
    w = max(0.0, min(1.0, p or 0)) * 100
    return f'<span class="bar {cls}"><i style="width:{w:.1f}%"></i></span>'


def status_tag(c):
    if c is None:
        return ''
    if c.bye:
        return '<span class="tag y" title="Clinched a first-round bye">y</span>'
    if c.clinched:
        return '<span class="tag x" title="Clinched a playoff spot">x</span>'
    if c.eliminated:
        return '<span class="tag e" title="Eliminated from playoff contention">e</span>'
    return ''


def form_dots(results):
    return ''.join(f'<i class="d {r.lower()}" title="{r}"></i>' for r in results)


def odds_chart(hist_pts, tid, height=160):
    if len(hist_pts) < 2:
        return ''
    W, H, pad, left = 640, height, 24, 44
    n = len(hist_pts) - 1
    xs = lambda i: left + (W - left - pad) * i / n
    ys = lambda p: H - pad - (H - 2 * pad) * p
    po = ' '.join(f'{xs(i):.1f},{ys(d[tid][0]):.1f}' for i, (_, d) in enumerate(hist_pts))
    ti = ' '.join(f'{xs(i):.1f},{ys(d[tid][1]):.1f}' for i, (_, d) in enumerate(hist_pts))
    grid = ''.join(f'<line x1="{left}" x2="{W - pad}" y1="{ys(v):.1f}" y2="{ys(v):.1f}" class="gl"/>'
                   f'<text x="{left - 8}" y="{ys(v) + 4:.1f}" class="ax" text-anchor="end">{int(v * 100)}%</text>'
                   for v in (0, 0.5, 1))
    labels = ''.join(f'<text x="{xs(i):.1f}" y="{H - 8}" class="ax" text-anchor="middle">{w}</text>'
                     for i, (w, _) in enumerate(hist_pts) if n <= 14 or i % 2 == 0)
    last_x, last_po = xs(n), ys(hist_pts[-1][1][tid][0])
    return (f'<figure class="chart"><svg viewBox="0 0 {W} {H}" role="img" aria-label="Playoff and title odds by week">'
            f'{grid}{labels}<polyline points="{po}" class="ln po"/><polyline points="{ti}" class="ln ti"/>'
            f'<circle cx="{last_x:.1f}" cy="{last_po:.1f}" r="4" class="dot po"/></svg>'
            f'<figcaption><span class="key po"></span>Playoff odds <span class="key ti"></span>Title odds '
            f'<span class="dim">· after each week (0 = preseason)</span></figcaption></figure>')


def section(title, inner, extra='', cls=''):
    return f'<section class="sec {cls}"><div class="sec-h"><h2>{title}</h2>{extra}</div>{inner}</section>'


# ================================================================ bracket

def bracket(S, seeded):
    spots = len(seeded)
    if spots < 2:
        return ''
    size = model.bracket_size(spots)
    order = model.bracket_order(size)
    slots = [(seeded[s - 1], s) if s <= spots else None for s in order]
    cols, rnd = [], 1
    while len(slots) > 1:
        week = S.reg_weeks + rnd
        matches, nxt = [], []
        for k in range(0, len(slots), 2):
            a, b = slots[k], slots[k + 1]
            if a is None or b is None:
                x = a or b
                matches.append(('bye', x))
                nxt.append(x)
                continue
            g = None
            if a is not TBD and b is not TBD:
                g = next((x for x in S.games if x.week == week and x.involves(a[0].id) and x.involves(b[0].id)), None)
            if g and g.played and g.winner:
                nxt.append(a if g.winner == a[0].id else b)
            else:
                nxt.append(TBD)
            matches.append(('game', a, b, g))
        weeks = S.round_len.get(rnd, 1)
        cols.append((S.round_name(week) + (f' ({weeks} weeks)' if weeks > 1 else ''), matches))
        if S.reseed and len(nxt) > 2:
            # best remaining seed plays the worst remaining seed; unknown winners fill the low slots
            known = sorted((x for x in nxt if x is not TBD), key=lambda x: x[1])
            pool = known + [TBD] * (len(nxt) - len(known))
            nxt = [p for i in range(len(pool) // 2) for p in (pool[i], pool[len(pool) - 1 - i])]
        slots = nxt
        rnd += 1
    champ = slots[0]

    def side(x, g):
        if x is TBD:
            return '<div class="bk-t tbd">TBD</div>'
        t, seed = x
        sc = f'<b>{f1(g.score_of(t.id))}</b>' if g and g.played else ''
        win = ' win' if g and g.played and g.winner == t.id else ''
        return f'<div class="bk-t{win}"><span class="seed">{seed}</span>{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a>{sc}</div>'

    html = ''
    for name, matches in cols:
        boxes = ''
        for m in matches:
            if m[0] == 'bye':
                boxes += (f'<div class="bk-m bye">{side(m[1], None)}<div class="bk-t dim">First-round bye</div></div>'
                          if m[1] is not TBD else '')
            else:
                boxes += f'<div class="bk-m">{side(m[1], m[3])}{side(m[2], m[3])}</div>'
        html += f'<div class="bk-col"><h3>{name.capitalize()}</h3>{boxes}</div>'
    if champ is not TBD and champ is not None:
        t = champ[0]
        html += (f'<div class="bk-col champ"><h3>Champion</h3><div class="bk-m"><div class="bk-t win">'
                 f'<span class="trophy">\U0001F3C6</span>{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a></div></div></div>')
    return f'<div class="bracket">{html}</div>'


def loser_bracket(S, bottom, sim=None):
    """Render the bottom-four consolation ladder (losers advance; loser of the last-place game loses the league)."""
    lad = model.loser_ladder(S, bottom)
    if not lad:
        return ''
    n = len(S.teams)
    seed_of = {t.id: n - len(bottom) + i + 1 for i, t in enumerate(bottom)}

    def side(t, g):
        if t is None:
            return '<div class="bk-t tbd">TBD</div>'
        sc = f'<b>{f1(g.score_of(t.id))}</b>' if g and g.played else ''
        win = ' win' if g and g.played and g.winner == t.id else ''
        lose = ' lose' if g and g.played and g.winner and g.winner != t.id else ''
        odds = (f'<span class="dim lb-odds">{pct(sim.team[t.id].loser)}</span>'
                if sim and not (g and g.played) and sim.team[t.id].loser is not None else '')
        return (f'<div class="bk-t{win}{lose}"><span class="seed">{seed_of[t.id]}</span>{badge(t, "sm")}'
                f'<a href="{team_href(t)}">{esc(t.name)}</a>{sc}{odds}</div>')

    html = ''
    for rnd, matches in lad.rounds:
        week = S.reg_weeks + rnd
        span = S.round_len.get(rnd, 1)
        when = f'Week {week}' if span == 1 else f'Weeks {week}-{week + span - 1}'
        boxes = ''.join(f'<div class="bk-m{" lb-last" if label.startswith("Last") else ""}"><div class="lb-label">{label}</div>'
                        f'{side(a, g)}{side(b, g)}</div>' for label, a, b, g in matches)
        html += f'<div class="bk-col"><h3>Round {rnd} <span class="dim">· {when}</span></h3>{boxes}</div>'
    if lad.loser:
        t = lad.loser
        html += (f'<div class="bk-col lb-champ"><h3>League loser</h3><div class="bk-m"><div class="bk-t lose">'
                 f'<span class="trophy">\U0001F6BD</span>{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a></div></div></div>')
    note = ('<p class="note">The bottom four play a consolation ladder: Week 14 winners play each other and losers play '
            'each other, then the two Round 2 losers meet in the last-place game. Lose that and you’re the league loser.'
            + (' Percentages are each team’s odds of ending up the league loser.' if sim else '') + '</p>')
    return f'<div class="bracket loser-bracket">{html}</div>{note}'


def seeded_teams(S):
    spots = S.playoff_teams
    if S.reg_done:
        seeds = sorted((t for t in S.teams if 0 < t.seed <= spots), key=lambda t: t.seed)
        if len(seeds) == spots:
            return seeds
    return [r.team for r in model.standings(S)[:spots]]


# ================================================================ pages

def page_home(ctx):
    L, S, H = ctx.L, ctx.S, ctx.H
    main, rail = '', ''
    lead_html, more = '', []
    if S.complete:
        story = stories.season_story(L, H, S)
        lead_html = article(story, lead=True)
        more = stories.week_stories(L, H, S, S.last_played_week)
    elif S.last_played_week:
        wk = stories.week_stories(L, H, S, S.last_played_week)
        if wk:
            lead_html = article(wk[0], anchor=f'g{wk[0].game.id}', lead=True)
            more = wk[1:]
    elif ctx.previews:
        lead_html = article(ctx.previews[0], lead=True)

    if lead_html:
        main += lead_html
    if more:
        cards = ''.join(
            f'<a class="card story-card" href="week-{s.week}.html#g{s.game.id}"><div class="dek">{s.dek}</div>'
            f'<h3>{s.headline}</h3><p>{_first_sentence(s.paras[0])}</p></a>' for s in more)
        main += section(f'More from {_week_label(S, more[0].week)}', f'<div class="cards">{cards}</div>')

    if ctx.previews and not S.complete:
        pv = ctx.previews[0]
        rail += (f'<div class="rail-box"><h3>{"Game of the Week" if pv.gotw else "Up next"}</h3>'
                 f'<a class="rail-story" href="week-{pv.game.week}.html#g{pv.game.id}"><b>{pv.headline}</b>'
                 f'<span>{esc(S.by_id[pv.line.fav].abbrev)} −{f1(pv.line.spread)} · O/U {f1(pv.line.total)}'
                 f'</span></a></div>')
    pr = ctx.pr[:5]
    if pr and S.last_played_week:
        rows = ''.join(f'<li><span class="rk">{x.rank}</span>{_move(ctx, x)}{badge(x.team, "sm")}'
                       f'<a href="{team_href(x.team)}">{esc(x.team.name)}</a><span class="dim">{stories.rec_of(x.row)}</span></li>'
                       for x in pr)
        rail += f'<div class="rail-box"><h3><a href="rankings.html">Power Rankings</a></h3><ol class="mini">{rows}</ol></div>'
    if ctx.sim and not S.complete:
        rows = ''.join(f'<li>{badge(S.by_id[t], "sm")}<a href="{team_href(S.by_id[t])}">{esc(S.by_id[t].name)}</a>'
                       f'{bar(ctx.sim.team[t].playoff if not S.reg_done else ctx.sim.team[t].title)}'
                       f'<span class="num">{pct(ctx.sim.team[t].playoff if not S.reg_done else ctx.sim.team[t].title, _sure(ctx, t))}</span></li>'
                       for t in sorted(ctx.sim.team, key=lambda t: -(ctx.sim.team[t].title if S.reg_done else ctx.sim.team[t].playoff + ctx.sim.team[t].title)))
        rail += (f'<div class="rail-box"><h3><a href="odds.html">{"Title odds" if S.reg_done else "Playoff odds"}</a></h3>'
                 f'<ul class="mini odds">{rows}</ul></div>')
        if ctx.sim.has_ladder:
            worst = sorted((t for t in ctx.sim.team if ctx.sim.team[t].loser >= 0.005), key=lambda t: -ctx.sim.team[t].loser)[:5]
            rows = ''.join(f'<li>{badge(S.by_id[t], "sm")}<a href="{team_href(S.by_id[t])}">{esc(S.by_id[t].name)}</a>'
                           f'{bar(ctx.sim.team[t].loser, "shame")}<span class="num">{pct(ctx.sim.team[t].loser)}</span></li>'
                           for t in worst)
            if rows:
                rail += (f'<div class="rail-box"><h3><a href="playoffs.html#loser-bracket">League loser odds</a></h3>'
                         f'<ul class="mini odds">{rows}</ul></div>')
    if S.last_played_week:
        aw = stories.week_awards(S, S.last_played_week)
        rows = ''.join(f'<li><small>{a}</small>{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a><span class="dim">{v}</span></li>'
                       for a, t, v in aw[:4])
        rail += f'<div class="rail-box"><h3>{_week_label(S, S.last_played_week)} awards</h3><ul class="mini awards">{rows}</ul></div>'

    body = f'<div class="front"><div class="front-main">{main}</div><aside class="rail">{rail}</aside></div>'
    if ctx.storylines:
        cards = ''.join(f'<div class="card sl"><div class="kicker">{c.kicker}</div><h3>{c.title}</h3><p>{c.body}</p></div>'
                        for c in ctx.storylines)
        body += section('Storylines to watch', f'<div class="cards three">{cards}</div>')
    if ctx.previews and not S.complete:
        boxes = ''.join(_line_card(S, p) for p in ctx.previews)
        body += section(f'{_week_label(S, S.next_week)} lines', f'<div class="cards lines">{boxes}</div>',
                        f'<a class="more" href="week-{S.next_week}.html">All previews →</a>')
    return layout(ctx, 'Home', body, 'home')


def _first_sentence(p):
    import html as _html
    import re
    text = _html.unescape(re.sub(r'<[^>]+>', '', p))
    m = re.match(r'(.+?[.!?])(\s|$)', text)
    return esc(m.group(1) if m else text)


def _sure(ctx, tid):
    c = ctx.clin.get(tid) if ctx.clin else None
    return bool(c and (c.clinched or c.eliminated))


def _move(ctx, x):
    prev = ctx.pr_prev.get(x.id)
    if not prev or prev == x.rank:
        return '<span class="mv">–</span>'
    d = prev - x.rank
    return f'<span class="mv {"up" if d > 0 else "dn"}">{"▲" if d > 0 else "▼"}{abs(d)}</span>'


def _line_card(S, p):
    ln, g = p.line, p.game
    rows = ''
    for tid in (g.away, g.home):
        t = S.by_id[tid]
        ml = ln.ml_home if tid == g.home else ln.ml_away
        pr = ln.p_home if tid == g.home else 1 - ln.p_home
        sp = f'−{f1(ln.spread)}' if tid == ln.fav and ln.spread else (f'+{f1(ln.spread)}' if ln.spread else 'PK')
        rows += (f'<div class="ln-row">{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a>'
                 f'<span class="sp">{sp}</span><span class="ml">{ml}</span><span class="wp">{pct(pr)}</span></div>')
    gotw = '<span class="pill">Game of the Week</span>' if p.gotw else ''
    link = (f'<a class="ln-more" href="week-{g.week}.html#g{g.id}">Preview →</a>'
            if g.week == S.next_week else '')
    return (f'<div class="card line-card">{gotw}<div class="ln-head"><span></span>'
            f'<span>Spread</span><span>ML</span><span>Win</span></div>{rows}'
            f'<div class="ln-foot"><span>O/U {f1(ln.total)}</span>{link}</div></div>')


def page_week(ctx, week):
    L, S, H = ctx.L, ctx.S, ctx.H
    weeks = sorted({g.week for g in S.games})
    pills = ''.join(f'<a href="week-{w}.html" class="{"on" if w == week else ""}{" fut" if w > S.last_played_week else ""}">'
                    f'{w if w <= S.reg_weeks else S.round_name(w)[:5].capitalize()}</a>' for w in weeks)
    body = f'<div class="pills">{pills}</div>'
    played = S.week_games(week, True)
    upcoming = S.week_games(week, False)
    label = _week_label(S, week)
    if played:
        body += f'<h1 class="page-h">{label} recaps</h1>'
        body += f'<div class="scoreboard">{"".join(scorebox(S, g) for g in played)}</div>'
        aw = stories.week_awards(S, week)
        if aw:
            body += ('<div class="awards">' + ''.join(
                f'<div class="award"><small>{a}</small><div>{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a></div>'
                f'<span class="dim">{v}</span></div>' for a, t, v in aw) + '</div>')
        body += ''.join(article(s, anchor=f'g{s.game.id}') for s in stories.week_stories(L, H, S, week))
    if upcoming:
        if week == S.next_week:
            pv = ctx.previews
            body += f'<h1 class="page-h">{label} previews</h1>'
            body += f'<div class="cards lines">{"".join(_line_card(S, p) for p in pv)}</div>'
            body += ''.join(article(p, anchor=f'g{p.game.id}') for p in pv)
        else:
            R = model.ratings(S)
            body += f'<h1 class="page-h">{label} schedule</h1><p class="dim">Lines are based on current team ratings and will move.</p>'
            body += f'<div class="cards lines">{"".join(_line_card(S, NS(line=model.line(R, g.home, g.away), game=g, gotw=False)) for g in upcoming)}</div>'
    return layout(ctx, label, body, 'week')


def page_standings(ctx):
    S, sim, clin = ctx.S, ctx.sim, ctx.clin
    st = model.standings(S)
    show_odds = sim and not S.reg_done and S.last_played_week
    rows = ''
    for r in st:
        cut = ' cut' if r.rank == S.playoff_teams else ''
        odds = (f'<td class="num">{pct(sim.team[r.id].playoff, _sure(ctx, r.id))}</td>' if show_odds else '')
        luck = f'{r.luck:+.1f}'
        rows += (f'<tr class="{cut}"><td class="num">{r.rank}</td><td>{team_cell(r.team)}</td>'
                 f'<td class="num">{status_tag(clin.get(r.id) if clin else None)}{stories.rec_of(r)}</td>'
                 f'<td class="num">{f1(r.pf)}</td><td class="num">{f1(r.pa)}</td><td class="num">{f1(r.ppg)}</td>'
                 f'<td class="num">{r.streak.kind}{r.streak.n or ""}</td><td class="form">{form_dots(r.last5)}</td>'
                 f'<td class="num">{record(r.ap_w, r.ap_l, r.ap_t)}</td>'
                 f'<td class="num {"pos" if r.luck > 0.5 else "neg" if r.luck < -0.5 else ""}">{luck}</td>{odds}</tr>')
    head = ('<tr><th>#</th><th>Team</th><th>W-L</th><th>PF</th><th>PA</th><th>PPG</th><th>Strk</th><th>Last 5</th>'
            '<th title="Record if you played every team every week">All-play</th><th title="Actual wins minus all-play expected wins">Luck</th>'
            + ('<th>Playoffs</th>' if show_odds else '') + '</tr>')
    body = (f'<h1 class="page-h">{S.year} standings</h1>'
            f'<div class="tbl-wrap"><table class="tbl"><thead>{head}</thead><tbody>{rows}</tbody></table></div>'
            f'<p class="note">Top {S.playoff_teams} make the playoffs (line marks the cut). '
            f'Ties are broken by {tiebreak_text(S)} (<a href="playoffs.html#tiebreakers">details</a>). '
            f'<b>x</b> clinched playoffs · <b>y</b> clinched bye · <b>e</b> eliminated. '
            f'<b>Luck</b> is actual wins minus the wins you would expect from your all-play record.</p>')
    return layout(ctx, 'Standings', body, 'standings')


def page_rankings(ctx):
    S = ctx.S
    week = S.latest_reg_week if not S.reg_done else S.reg_weeks
    items = ''
    for x in ctx.pr:
        blurb = stories.polish(stories.pr_blurb(S, x, ctx.pr_prev.get(x.id), ctx.sim if not S.complete else None, ctx.H))
        items += (f'<li class="pr"><div class="pr-rank">{x.rank}{_move(ctx, x)}</div>{badge(x.team, "lg")}'
                  f'<div class="pr-body"><div class="pr-top"><a class="pr-name" href="{team_href(x.team)}">{esc(x.team.name)}</a>'
                  f'<span class="dim">{stories.rec_of(x.row)} · rating {f1(x.mu)}</span></div><p>{blurb}</p></div></li>')
    body = (f'<h1 class="page-h">Power Rankings{f" · after Week {week}" if week else ""}</h1>'
            f'<p class="note">Rankings blend team strength (points per week, adjusted for a small sample), record and '
            f'form over the last three weeks. Arrows show movement from the previous week.</p><ol class="pr-list">{items}</ol>')
    return layout(ctx, 'Power Rankings', body, 'rankings')


def page_odds(ctx):
    S, sim, clin = ctx.S, ctx.sim, ctx.clin
    body = '<h1 class="page-h">Sportsbook</h1>'
    if ctx.previews and not S.complete:
        body += section(f'{_week_label(S, S.next_week)} lines', f'<div class="cards lines">{"".join(_line_card(S, p) for p in ctx.previews)}</div>')
    if not sim or S.complete:
        body += '<p class="note">The season is over. Odds return when next season starts.</p>'
        return layout(ctx, 'Odds', body, 'odds')
    prev = ctx.sim_prev
    teams = sorted(S.teams, key=lambda t: -(sim.team[t.id].title + sim.team[t.id].playoff))
    st = model.standings_map(S)
    fut = ''.join(f'<tr><td>{team_cell(t, False)}</td><td class="num">{pct(sim.team[t.id].title)}</td>'
                  f'<td class="num ml">{model.moneyline(sim.team[t.id].title) if sim.team[t.id].title >= 0.005 else "OFF"}</td>'
                  f'<td class="num">{pct(sim.team[t.id].final)}</td></tr>'
                  for t in sorted(S.teams, key=lambda t: -sim.team[t.id].title))
    body += section('Championship futures', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Team</th><th>Title</th>'
                    f'<th>Moneyline</th><th>Reach final</th></tr></thead><tbody>{fut}</tbody></table></div>')
    spots = sim.spots
    seed_head = ''.join(f'<th>{i + 1}</th>' for i in range(spots))
    rows = ''
    for t in teams:
        o = sim.team[t.id]
        sure = _sure(ctx, t.id)
        delta = ''
        if prev and not S.reg_done:
            d = o.playoff - prev.team[t.id].playoff
            delta = f'<td class="num {"pos" if d > 0.005 else "neg" if d < -0.005 else ""}">{signed_pct(d)}</td>'
        cells = ''.join(f'<td class="heat" style="--a:{p:.3f}">{round(p * 100) if p >= 0.005 else ""}</td>' for p in o.seeds)
        rows += (f'<tr><td>{team_cell(t, False)}</td><td class="num">{status_tag(clin.get(t.id))}{stories.rec_of(st[t.id])}</td>'
                 f'<td class="num">{f1(o.proj_wins)}</td><td class="num"><b>{pct(o.playoff, sure)}</b></td>{delta}'
                 + (f'<td class="num">{pct(o.bye, bool(clin[t.id].bye or clin[t.id].no_bye))}</td>' if sim.byes else '')
                 + f'<td class="num">{pct(o.title)}</td>'
                 + (f'<td class="num">{pct(o.loser)}</td>' if sim.has_ladder else '') + f'{cells}</tr>')
    head = ('<tr><th>Team</th><th>Rec</th><th>Proj W</th><th>Playoffs</th>' + ('<th>Δ wk</th>' if prev and not S.reg_done else '')
            + ('<th>Bye</th>' if sim.byes else '') + '<th>Title</th>'
            + ('<th title="Chance of losing the last-place game">Loser</th>' if sim.has_ladder else '') + f'{seed_head}</tr>')
    body += section('Playoff odds', f'<div class="tbl-wrap"><table class="tbl odds-tbl"><thead>{head}</thead><tbody>{rows}</tbody></table></div>'
                    f'<p class="note">Seed columns show the chance (%) of finishing in each playoff seed. Based on {sim.n:,} simulations of the rest of the season.</p>')
    if sim.has_ladder:
        lt = sorted((t for t in S.teams if sim.team[t.id].loser_bracket and sim.team[t.id].loser_bracket >= 0.0005),
                    key=lambda t: -sim.team[t.id].loser)
        lrows = ''.join(
            f'<tr><td>{team_cell(t, False)}</td><td class="num">{stories.rec_of(st[t.id])}</td>'
            f'<td class="num">{pct(sim.team[t.id].loser_bracket)}</td><td class="num">{pct(sim.team[t.id].loser_game)}</td>'
            f'<td class="num"><b>{pct(sim.team[t.id].loser)}</b></td>'
            f'<td class="num ml">{model.moneyline(sim.team[t.id].loser) if sim.team[t.id].loser >= 0.005 else "OFF"}</td></tr>'
            for t in lt)
        body += section('League loser futures', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Team</th><th>Rec</th>'
                        f'<th>Loser bracket</th><th>Last-place game</th><th>League loser</th><th>Moneyline</th></tr></thead>'
                        f'<tbody>{lrows}</tbody></table></div><p class="note">The bottom four after the regular season play the '
                        f'loser bracket; whoever loses the last-place game is the league loser. '
                        f'<a href="playoffs.html#loser-bracket">See the loser bracket</a>.</p>')
    body += section('How the odds work', f'''<div class="prose"><p>Each team gets a rating: its points per week this season, blended with the
league average as if it had also played {model.PRIOR_GAMES} average games, so a hot start doesn't count for too much. Weekly scores are
simulated around that rating with the league's actual week-to-week spread ({f1(sim.ratings.sd)} points). Every remaining regular-season game and
the full playoff bracket is played out {sim.n:,} times, using the league's real tiebreaker.</p>
<p>Spreads are the difference in ratings. Moneylines are fair odds with no house cut. A clinch or elimination tag (x, y, e) is
only shown when it's mathematically certain, not just likely.</p></div>''')
    return layout(ctx, 'Odds', body, 'odds')


def page_playoffs(ctx):
    S, sim, clin = ctx.S, ctx.sim, ctx.clin
    body = '<h1 class="page-h">Playoff picture</h1>'
    seeded = seeded_teams(S)
    title = 'Bracket' if S.reg_done else 'If the season ended today'
    extra = '' if S.reg_done else '<a class="more" href="machine.html">Pick results in the Playoff Machine →</a>'
    body += section(title, bracket(S, seeded), extra)
    if sim and not S.reg_done:
        st = model.standings(S)
        cards = ''
        for r in st:
            t, o, c = r.team, sim.team[r.id], clin[r.id]
            g = c.next_game
            lines = []
            if c.bye:
                status = '<span class="chip good">Clinched bye</span>'
            elif c.clinched:
                status = '<span class="chip good">Clinched playoffs</span>'
            elif c.eliminated:
                status = '<span class="chip bad">Eliminated</span>'
            else:
                status = f'<span class="chip">{pct(o.playoff)} to make it</span>'
            if g and not c.eliminated:
                opp = S.by_id[g.other(t.id)]
                lines.append(f'<div class="sc-next">Week {g.week}: {"vs" if g.home == t.id else "at"} {tlink(opp)}</div>')
                if not c.clinched:
                    win = ('<b class="good">clinches a spot</b>' if c.win_clinches else pct(o.if_win)) if o.if_win is not None else '-'
                    loss = ('<b class="bad">eliminated</b>' if c.loss_eliminates else pct(o.if_loss)) if o.if_loss is not None else '-'
                    lines.append(f'<div class="sc-split"><div><small>With a win</small>{win}</div><div><small>With a loss</small>{loss}</div></div>')
                elif sim.byes and not c.bye and not c.no_bye:
                    extra = '<div><small>With a win</small><b class="good">clinches bye</b></div>' if c.win_bye else ''
                    lines.append(f'<div class="sc-split"><div><small>Bye odds</small>{pct(o.bye)}</div>{extra}</div>')
            root = sim.rooting.get(t.id) or []
            if root and not c.clinched and not c.eliminated:
                items = ''.join(f'<li>{badge(S.by_id[x.root_for], "sm")}<span><b>{esc(S.by_id[x.root_for].name)}</b> over '
                                f'{esc(S.by_id[x.against].name)}</span><span class="num pos">+{round(x.swing * 100)}</span></li>'
                                for x in root[:3])
                lines.append(f'<div class="sc-root"><small>Root for (playoff odds swing)</small><ul>{items}</ul></div>')
            cards += (f'<div class="card scen">{badge(t, "lg")}<div><div class="sc-top"><a class="pr-name" href="{team_href(t)}">{esc(t.name)}</a>'
                      f'<span class="dim">{stories.rec_of(r)} · {ordinal(r.rank)}</span></div>{status}{"".join(lines)}</div></div>')
        exact = all(v.exact for v in clin.values())
        body += section('Scenarios', f'<div class="cards two">{cards}</div><p class="note">Clinch and elimination calls are '
                        f'{"exact: every remaining combination of results was checked against the full tiebreaker rules. Head-to-head and division-record tiebreakers are settled from actual results; points-based tiebreakers are treated as able to go either way, since those points haven’t been scored yet" if exact else "conservative until the final few weeks"}. '
                        f'Percentages come from {sim.n:,} simulations that apply every tiebreaker.</p>')
    bottom = model.bottom_teams(S)
    if bottom:
        lb = loser_bracket(S, bottom, sim if not S.complete else None)
        body += (f'<section class="sec" id="loser-bracket"><div class="sec-h"><h2>Loser bracket'
                 f'{"" if S.reg_done else ": if the season ended today"}</h2></div>{lb}</section>')
    body += tiebreak_section(S)
    return layout(ctx, 'Playoff Picture', body, 'playoffs')


def tiebreak_text(S):
    from . import tiebreak as tb
    seq = [tb.LABEL[c] for c in tb.sequence(S.seed_rule) if c != 'div' or S.multi_div]
    return ', then '.join(seq)


def tiebreak_section(S):
    from . import tiebreak as tb
    seq = [c for c in tb.sequence(S.seed_rule) if c != 'div' or S.multi_div]
    notes = {
        'h2h': 'Record in games between the tied teams. Only used if every tied team has played each of the others '
               'the same number of times; otherwise it’s skipped.',
        'pf': 'Most regular-season points scored.',
        'div': 'Best record in games against division opponents.',
        'pa': 'Most regular-season points allowed (the tougher schedule wins).',
        'coin': 'A virtual coin flip.',
    }
    steps = ''.join(f'<li><b>{tb.LABEL[c].capitalize()}</b>{" <span class=\"chip\">league setting</span>" if i == 0 else ""}'
                    f'<span class="dim"> — {notes[c]}</span></li>' for i, c in enumerate(seq))
    pre = ('<li><b>Division winners</b><span class="dim"> — take the top seeds, ordered by record.</span></li>'
           if S.multi_div else '')
    rules = (f'<ol class="tb-steps">{pre}<li><b>Winning percentage</b><span class="dim"> — best record gets the '
             f'higher seed.</span></li>{steps}</ol>'
             '<p class="note">With three or more teams tied, seeds are handed out one at a time: the tiebreakers pick the '
             'best team, it takes the seed, and the process starts over (from the top of the list) for the teams still tied. '
             + (f'The playoff bracket is <b>reseeded</b> after each round, so the best remaining seed always plays the worst. '
                if S.reseed else '') +
             'A playoff game that ends tied goes to the higher seed.</p>')
    ties = ''
    if not S.complete:
        for note in model.tie_notes(S):
            st = model.standings_map(S)
            rec = stories.rec_of(st[note.teams[0].id])
            steps_txt = []
            for s in note.steps:
                others = [t for t in s.among if t.id != s.team.id]
                val = ''
                if s.by == 'pf':
                    val = ' (' + ', '.join(f'{esc(t.abbrev)} {f1(st[t.id].pf)}' for t in s.among) + ')'
                elif s.by == 'pa':
                    val = ' (' + ', '.join(f'{esc(t.abbrev)} {f1(st[t.id].pa)}' for t in s.among) + ')'
                steps_txt.append(f'{tlink(s.team)} {"win" if len(others) == 1 else "come out on top of"} '
                                 f'{" and ".join(tlink(t) for t in others)} on <b>{tb.LABEL[s.by]}</b>{val}')
            ties += (f'<li><div><b>{" / ".join(esc(t.name) for t in note.teams)}</b> <span class="dim">all {rec}</span></div>'
                     f'<div>{"; then ".join(steps_txt)}.</div></li>')
        if ties:
            ties = f'<h3 class="tb-h">Ties right now</h3><ul class="tb-ties">{ties}</ul>'
    return f'<section class="sec" id="tiebreakers"><div class="sec-h"><h2>Tiebreakers</h2></div>{rules}{ties}</section>'


def machine_data(S):
    """Everything the in-browser Playoff Machine needs: current standings, remaining games, ratings."""
    from . import tiebreak as tb
    R = model.ratings(S)
    B = model.base_stats(S)
    ids, ix = B.ids, B.ix
    st = model.standings_map(S)
    games = [g for g in S.games if not g.playoff and not g.played]
    return {
        'year': S.year,
        'seq': [c for c in tb.sequence(S.seed_rule) if c != 'div' or S.multi_div],
        'labels': tb.LABEL,
        'multi': S.multi_div,
        'reseed': S.reseed,
        'roundLen': [S.round_len.get(r, 1) for r in range(1, S.rounds + 1)],
        'spots': min(S.playoff_teams, B.n),
        'ladder': B.n >= min(S.playoff_teams, B.n) + 4,
        'sd': round(R.sd, 3),
        'mu': [round(R.mu[t], 3) for t in ids],
        'w0': B.wins, 'gp0': B.gp, 'pf0': [round(x, 2) for x in B.pf], 'pa0': [round(x, 2) for x in B.pa],
        'hw': B.hw, 'hg': B.hg, 'dw0': B.dw, 'dg0': B.dg, 'div': B.div,
        'wins': [st[t].w for t in ids],
        'losses': [st[t].l for t in ids],
        'ties': [st[t].t for t in ids],
        'teams': [{'name': t.name, 'abbrev': t.abbrev, 'href': team_href(t), 'badge': badge(t, 'sm')} for t in S.teams],
        'games': [{'week': g.week, 'h': ix[g.home], 'a': ix[g.away],
                   'p': round(model.win_prob(R, g.home, g.away), 4)} for g in games],
    }


def page_machine(ctx):
    import json
    S = ctx.S
    body = '<h1 class="page-h">Playoff Machine</h1>'
    if S.reg_done:
        body += ('<p class="note">The regular season is over, so the playoff field is set. '
                 'See the <a href="playoffs.html">bracket</a>.</p>')
        return layout(ctx, 'Playoff Machine', body, 'machine')
    data = json.dumps(machine_data(S), separators=(',', ':')).replace('</', '<\\/')
    body += f'''<p class="note">Pick a winner for any remaining game (click a team, click again to undo). Everything below
updates instantly: playoff odds from 20,000 simulations of the games you leave open, exact clinch and elimination math,
what every team needs, and every playoff field that can still happen, ranked by likelihood. Your picks are saved in the
page address, so you can bookmark or share a scenario.</p>
<div class="pm-bar">
  <button type="button" data-act="reset">Reset</button>
  <button type="button" data-act="favorites">Pick all favorites</button>
  <button type="button" data-act="random">Random results</button>
  <span class="pm-count" id="pm-count"></span>
</div>
<div class="pm-mode" id="pm-mode">
  <span>Points-based tiebreakers ({tiebreak_text(S)}):</span>
  <label><input type="radio" name="pm-mode" value="strict" checked> Undecided <small>(strict math: points still to be scored could change them)</small></label>
  <label><input type="radio" name="pm-mode" value="current"> Use current totals <small>(assume today’s points order holds)</small></label>
</div>
<div class="pm-grid">
  <section class="pm-games" id="pm-games"></section>
  <section class="pm-side"><div class="sec-h"><h2>Projected standings</h2></div><div id="pm-table"></div></section>
</div>
<section class="sec"><div class="sec-h"><h2>What each team needs</h2></div><div id="pm-needs" class="cards two"></div></section>
<section class="sec"><div class="sec-h"><h2>Possible playoff fields, most to least likely</h2></div><div id="pm-fields"></div></section>
<script>window.PM_DATA = {data};</script>
<script src="machine.js"></script>'''
    return layout(ctx, 'Playoff Machine', body, 'machine')


def page_live(ctx):
    body = '''<div class="lv-head"><h1 class="page-h" id="lv-title">Live</h1>
<div class="lv-meta"><span id="lv-status" class="dim">Connecting…</span>
<button type="button" id="lv-refresh" class="lv-btn">Refresh now</button></div></div>
<div id="lv-error"></div>
<div id="lv-body">
  <div class="card lv-offline" id="lv-help" hidden>
    <h3>Live mode isn’t running</h3>
    <p>Live scores come straight from ESPN, which only works through the small live server on your computer.
    Double-click <code>live.bat</code> in the league site folder. It opens this page at
    <code>http://localhost:8765/live.html</code> and refreshes scores about once a minute while it’s open.</p>
  </div>
</div>
<script src="live.js"></script>'''
    return layout(ctx, 'Live', body, 'live')


def page_team(ctx, o):
    L, S, H = ctx.L, ctx.S, ctx.H
    cur = next((s for s in o.seasons if s.year == S.year), None)
    t = o.team
    trophies = ''.join(f'<span class="trophy" title="{y} champion">\U0001F3C6 {y}</span>' for y in sorted(o.titles))
    trophies += ''.join(f'<span class="trophy shame" title="{y} league loser">\U0001F6BD {y}</span>' for y in sorted(o.loser_years))
    body = (f'<div class="team-hero">{badge(t, "xl")}<div><h1>{esc(t.name)}</h1><div class="dim">{esc(o.name)} · '
            f'{len(o.seasons)} season{"s" if len(o.seasons) != 1 else ""} · all-time {record(o.w, o.l, o.t)}</div>'
            f'<div class="trophies">{trophies}</div></div></div>')
    if cur:
        r = cur.row
        stats = [('Record', stories.rec_of(r)), ('Standing', ordinal(r.rank) if r.gp else '-'),
                 ('Points for', f1(r.pf)), ('Rating', f1(model.ratings(S).mu[t.id]))]
        if ctx.sim and not S.complete:
            stats += [('Playoffs', pct(ctx.sim.team[t.id].playoff, _sure(ctx, t.id))), ('Title', pct(ctx.sim.team[t.id].title))]
            if ctx.sim.has_ladder:
                stats += [('League loser', pct(ctx.sim.team[t.id].loser))]
        if S.complete:
            stats += [('Finish', _finish(cur))]
        tiles = ''.join(f'<div class="stat"><small>{k}</small><b>{v}</b></div>' for k, v in stats)
        inner = f'<div class="stats">{tiles}</div>'
        if ctx.odds_hist and not S.reg_done:
            inner += odds_chart(ctx.odds_hist, t.id)
        R = model.ratings(S)
        rows = ''
        for g in S.team_games(t.id):
            opp = S.by_id[g.other(t.id)]
            where = 'vs' if g.home == t.id else 'at'
            if g.played:
                res = 'W' if g.winner == t.id else 'T' if g.winner == 0 else 'L'
                cell = f'<span class="res {res.lower()}">{res}</span> {f1(g.score_of(t.id))}-{f1(g.score_of(opp.id))}'
                link = f'week-{g.week}.html#g{g.id}'
            else:
                ln = model.line(R, g.home, g.away)
                p = ln.p_home if g.home == t.id else 1 - ln.p_home
                sp = ('−' if ln.fav == t.id else '+') + f1(ln.spread) if ln.spread else 'PK'
                cell = f'<span class="dim">{sp} · {pct(p)} to win</span>'
                link = f'week-{g.week}.html#g{g.id}'
            rows += (f'<tr><td><a href="{link}">{_week_label(S, g.week)}</a></td><td>{where} {badge(opp, "sm")}'
                     f'<a href="{team_href(opp)}">{esc(opp.name)}</a></td><td>{cell}</td></tr>')
        inner += f'<div class="tbl-wrap"><table class="tbl sched"><thead><tr><th>Week</th><th>Opponent</th><th>Result / line</th></tr></thead><tbody>{rows}</tbody></table></div>'
        body += section(f'{S.year} season', inner)

    rows = ''
    for s in reversed(o.seasons):
        r = s.row
        rows += (f'<tr><td><a href="season-{s.year}.html">{s.year}</a></td><td>{esc(s.team.name)}</td>'
                 f'<td class="num">{stories.rec_of(r)}</td><td class="num">{f1(r.pf)}</td><td class="num">{ordinal(r.rank) if r.gp else "-"}</td>'
                 f'<td>{_finish(s)}</td></tr>')
    body += section('Season by season', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Year</th><th>Team</th>'
                    f'<th>Record</th><th>PF</th><th>Reg. finish</th><th>Result</th></tr></thead><tbody>{rows}</tbody></table></div>')

    rows = ''
    for other in sorted(H.owners.values(), key=lambda x: x.name):
        if other.id == o.id:
            continue
        s = history.series(H, o.id, other.id)
        if not s.games:
            continue
        last = s.games[-1]
        lw = last.season.by_id.get(last.game.winner)
        rows += (f'<tr><td>{team_cell(other.team)}</td><td class="num {"pos" if s.w > s.l else "neg" if s.l > s.w else ""}">'
                 f'{record(s.w, s.l, s.t)}</td><td class="dim">{last.year} wk {last.week}: '
                 f'{esc(lw.name) + " won" if lw else "tie"} {f1(max(last.game.hs, last.game.as_))}-{f1(min(last.game.hs, last.game.as_))}</td></tr>')
    body += section('Head to head', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Opponent</th><th>All-time</th>'
                    f'<th>Last meeting</th></tr></thead><tbody>{rows}</tbody></table></div>')
    return layout(ctx, t.name, body, '')


def _finish(s):
    if s.champ:
        return '<span class="chip good">\U0001F3C6 Champion</span>'
    if s.runner:
        return '<span class="chip">Runner-up</span>'
    if getattr(s, 'loser', False):
        return '<span class="chip bad">\U0001F6BD League loser</span>'
    if s.finish:
        return f'{ordinal(s.finish)}' + (' · playoffs' if s.made_playoffs else '')
    if not s.season.complete:
        return '<span class="dim">In progress</span>'
    return '-'


def page_history(ctx):
    L, H = ctx.L, ctx.H
    champs = ''.join(
        f'<a class="card champ-card" href="season-{c.year}.html"><div class="yr">{c.year}</div><div class="cup">\U0001F3C6</div>'
        f'{badge(c.team, "lg")}<b>{esc(c.team.name)}</b><small>{esc(c.owner.name)}</small>'
        + (f'<span class="dim">def. {esc(c.runner.name)} {f1(c.game.score_of(c.team.id))}-{f1(c.game.score_of(c.runner.id))}</span>'
           if c.game and c.runner else '') + '</a>' for c in H.champions)
    body = '<h1 class="page-h">League history</h1>'
    if champs:
        body += section('Champions', f'<div class="champs">{champs}</div>')
    shame = ''.join(
        f'<a class="card champ-card loser-card" href="season-{x.year}.html"><div class="yr">{x.year}</div><div class="cup">\U0001F6BD</div>'
        f'{badge(x.team, "lg")}<b>{esc(x.team.name)}</b><small>{esc(x.owner.name)}</small>'
        + (f'<span class="dim">lost to {esc(x.opp.name)} {f1(x.game.score_of(x.team.id))}-{f1(x.game.score_of(x.opp.id))}</span>'
           if x.game and x.opp else '') + '</a>' for x in H.losers)
    if shame:
        body += section('League losers', f'<div class="champs">{shame}</div>')
    rows = ''
    for o in sorted(H.owners.values(), key=lambda o: (-len(o.titles), -o.pct)):
        rows += (f'<tr><td>{team_cell(o.team)}</td><td class="num">{len(o.seasons)}</td><td class="num">{record(o.w, o.l, o.t)}</td>'
                 f'<td class="num">{o.pct:.3f}</td><td class="num">{f1(o.ppg)}</td><td class="num">{o.playoffs}</td>'
                 f'<td class="num">{record(o.pw, o.pl)}</td><td class="num">{"\U0001F3C6" * len(o.titles) or "-"}</td>'
                 f'<td class="num">{len(o.runner_ups) or "-"}</td><td class="num">{"\U0001F6BD" * len(o.loser_years) or "-"}</td>'
                 f'<td class="num">{f1(o.avg_finish) if o.avg_finish else "-"}</td></tr>')
    body += section('All-time standings', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Franchise</th><th>Yrs</th>'
                    f'<th>W-L</th><th>Pct</th><th>PPG</th><th>Playoffs</th><th>Playoff W-L</th><th>Titles</th><th>Runner-up</th>'
                    f'<th>League loser</th><th>Avg finish</th></tr></thead><tbody>{rows}</tbody></table></div>')

    R = H.records

    def game_rows(lst, val):
        return ''.join(f'<tr><td class="num"><b>{val(s)}</b></td><td>{badge(s.team, "sm")}<a href="{team_href(s.team)}">{esc(s.team.name)}</a></td>'
                       f'<td class="dim">vs {esc(s.opp.name)}, {s.x.year} {_week_label(s.x.season, s.x.week)}</td></tr>' for s in lst)

    def season_rows(lst, val):
        return ''.join(f'<tr><td class="num"><b>{val(s)}</b></td><td>{badge(s.team, "sm")}<a href="{team_href(s.team)}">{esc(s.team.name)}</a></td>'
                       f'<td class="dim">{s.year}</td></tr>' for s in lst)

    def box(title, rows):
        return f'<div class="card rb"><h3>{title}</h3><table class="tbl compact"><tbody>{rows}</tbody></table></div>'

    streak_rows = ''.join(f'<tr><td class="num"><b>{s.n}</b></td><td>{badge(s.team, "sm")}<a href="{team_href(s.team)}">{esc(s.team.name)}</a></td>'
                          f'<td class="dim">{s.start.year} wk {s.start.week} – {s.end.year} wk {s.end.week}{" (active)" if s.active else ""}</td></tr>'
                          for s in R.streaks)
    books = (box('Highest scores', game_rows(R.high, lambda s: f1(s.score)))
             + box('Lowest scores', game_rows(R.low, lambda s: f1(s.score)))
             + box('Biggest blowouts', game_rows(R.blowouts, lambda s: f1(s.score - s.opp_score)))
             + box('Closest games', game_rows(R.closest, lambda s: f2(s.score - s.opp_score)))
             + box('Most points in a season', season_rows(R.season_pf, lambda s: f1(s.row.pf)))
             + box('Best regular seasons', season_rows(R.best_records, lambda s: stories.rec_of(s.row)))
             + (box('Longest win streaks', streak_rows) if streak_rows else ''))
    body += section('Record book', f'<div class="cards rbs">{books}</div>')

    owners = sorted(H.owners.values(), key=lambda o: o.name)
    head = ''.join(f'<th title="{esc(o.name)}">{esc(o.first[:8])}</th>' for o in owners)
    rows = ''
    for a in owners:
        cells = ''
        for b in owners:
            if a.id == b.id:
                cells += '<td class="self"></td>'
                continue
            s = history.series(H, a.id, b.id)
            n = s.w + s.l + s.t
            share = (s.w + 0.5 * s.t) / n if n else 0.5
            cells += (f'<td class="h2h" style="--s:{share:.2f}" title="{esc(a.first)} vs {esc(b.first)}">{record(s.w, s.l, s.t) if n else ""}</td>')
        rows += f'<tr><th class="rowh">{badge(a.team, "sm")}<a href="{team_href(a.team)}">{esc(a.first)}</a></th>{cells}</tr>'
    body += section('Head-to-head matrix', f'<div class="tbl-wrap"><table class="tbl matrix"><thead><tr><th></th>{head}</tr></thead>'
                    f'<tbody>{rows}</tbody></table></div><p class="note">Read across: the row owner’s record against the column owner, playoffs included.</p>')
    body += section('Season recaps', f'<div class="cards three">{recap_cards(ctx)}</div>')
    return layout(ctx, 'History', body, 'history')


def recap_cards(ctx):
    out = ''
    for S in reversed(ctx.L.seasons):
        rc = ctx.recaps.get(S.year)
        if S.complete:
            C = S.by_id[S.champion]
            sub = f'{badge(C, "sm")}<span>\U0001F3C6 {esc(C.name)}</span>'
        else:
            sub = f'<span class="chip live">In progress</span><span class="dim">through Week {S.latest_reg_week}</span>'
        head = rc.headline if rc else f'{S.year} season'
        out += (f'<a class="card recap-card" href="season-{S.year}.html"><div class="yr">{S.year}</div>'
                f'<h3>{head}</h3><div class="recap-sub">{sub}</div><span class="more">Read the recap →</span></a>')
    return out


def recap_html(rc):
    secs = ''.join(f'<h2 class="rc-h">{title}</h2>' + ''.join(f'<p>{p}</p>' for p in paras) for title, paras in rc.sections)
    if rc.games:
        secs += ('<h2 class="rc-h">Games of the year</h2><dl class="rc-games">' +
                 ''.join(f'<dt>{label}</dt><dd>{text}</dd>' for label, text in rc.games) + '</dl>')
    awards = ''.join(f'<div class="award"><small>{a}</small><div>{badge(t, "sm")}<a href="{team_href(t)}">{esc(t.name)}</a></div>'
                     f'<span class="dim">{esc(v)}</span></div>' for a, t, v in rc.awards)
    caps = ''.join(f'<div class="card rc-cap"><div class="rc-cap-top">{badge(c.team, "lg")}<div><a class="pr-name" '
                   f'href="{team_href(c.team)}">{esc(c.team.name)}</a><div class="dim">{esc(c.team.owner)}</div></div>'
                   f'<span class="chip{" good" if "Champion" in c.tag else ""}">{c.tag}</span></div>'
                   f'<div class="rc-stats">{c.stats}</div><p>{c.text}</p></div>' for c in rc.capsules)
    return (f'<article class="story lead recap"><div class="dek">{rc.dek}</div><h1>{rc.headline}</h1>'
            f'<div class="byline">By {esc(rc.byline)}</div><div class="body">{secs}</div></article>'
            + section('Season awards' if rc.complete else 'Awards so far', f'<div class="awards">{awards}</div>')
            + section('Team by team', f'<div class="cards two">{caps}</div>'))


def page_season(ctx, S):
    L, H = ctx.L, ctx.H
    others = ''.join(f'<a href="season-{s.year}.html" class="{"on" if s is S else ""}">{s.year}</a>' for s in reversed(L.seasons))
    body = f'<div class="pills">{others}</div><h1 class="page-h">{S.year} season</h1>'
    rc = ctx.recaps.get(S.year)
    if rc:
        body += recap_html(rc)
    else:
        story = stories.season_story(L, H, S)
        if story:
            body += article(story, lead=True)
    if S.reg_done:
        body += section('Playoff bracket', bracket(S, seeded_teams(S)))
        bottom = model.bottom_teams(S)
        if bottom:
            body += section('Loser bracket', loser_bracket(S, bottom))
    st = model.standings(S)
    if S.complete:
        fin = sorted(S.teams, key=lambda t: t.final_rank or 99)
        rows = ''.join(f'<tr><td class="num">{t.final_rank or "-"}</td><td>{team_cell(t)}</td>'
                       f'<td class="num">{stories.rec_of(model.standings_map(S)[t.id])}</td></tr>' for t in fin)
        body += section('Final standings', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>Team</th>'
                        f'<th>Reg. record</th></tr></thead><tbody>{rows}</tbody></table></div>')
    rows = ''.join(f'<tr><td class="num">{r.rank}</td><td>{team_cell(r.team)}</td><td class="num">{stories.rec_of(r)}</td>'
                   f'<td class="num">{f1(r.pf)}</td><td class="num">{f1(r.pa)}</td><td class="num">{record(r.ap_w, r.ap_l, r.ap_t)}</td></tr>'
                   for r in st)
    body += section('Regular season', f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>Team</th><th>W-L</th>'
                    f'<th>PF</th><th>PA</th><th>All-play</th></tr></thead><tbody>{rows}</tbody></table></div>')
    weeks = ''
    for w in sorted({g.week for g in S.games if g.played}):
        boxes = ''.join(scorebox(S, g, recap=False) for g in S.week_games(w, True))
        weeks += f'<div class="wk"><h3>{_week_label(S, w)}</h3><div class="scoreboard">{boxes}</div></div>'
    if S is ctx.S:
        weeks = '<p class="note">This season’s full recaps are on the <a href="index.html">weekly pages</a>.</p>' + weeks
    body += section('Results', weeks)
    return layout(ctx, f'{S.year} season', body, 'history')


# ================================================================ build

def build(L, out_dir, log=print):
    S = L.current
    H = history.build(L)
    sim = model.simulate(S) if not S.complete else None
    clin = model.clinch(S) if not S.complete else {}
    latest = S.latest_reg_week
    sim_prev = model.sim_at(S, latest - 1) if latest >= 1 and not S.reg_done else None
    through = min(S.last_played_week, S.reg_weeks)
    pr = model.power_rankings(S, through)
    pr_prev = {x.id: x.rank for x in model.power_rankings(S, through - 1)} if through >= 2 else {}
    previews = stories.week_previews(L, H, S, S.next_week, sim, clin) if S.next_week else []
    ctx = NS(L=L, S=S, H=H, sim=sim, clin=clin, sim_prev=sim_prev, pr=pr, pr_prev=pr_prev, previews=previews,
             storylines=stories.storylines(L, H, S, sim, clin) if not S.complete else [],
             odds_hist=model.odds_history(S) if sim and latest else None,
             focus_week=S.last_played_week or S.next_week,
             built=datetime.datetime.now().strftime('%b %d, %Y %I:%M %p'))
    ctx.ticker = ticker(ctx)
    from . import recap
    ctx.recaps = {}
    for s in L.seasons:
        rc = recap.season_recap(L, H, s, sim if s is S else None)
        if rc:
            ctx.recaps[s.year] = rc

    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        if name.endswith('.html'):
            os.remove(os.path.join(out_dir, name))
    shutil.copy(os.path.join(HERE, 'style.css'), os.path.join(out_dir, 'style.css'))
    shutil.copy(os.path.join(HERE, 'machine.js'), os.path.join(out_dir, 'machine.js'))
    shutil.copy(os.path.join(HERE, 'live.js'), os.path.join(out_dir, 'live.js'))
    with open(os.path.join(out_dir, 'robots.txt'), 'w', encoding='utf-8') as fh:
        fh.write('User-agent: *\nDisallow: /\n')

    pages = {'index.html': page_home(ctx), 'standings.html': page_standings(ctx), 'rankings.html': page_rankings(ctx),
             'odds.html': page_odds(ctx), 'playoffs.html': page_playoffs(ctx), 'history.html': page_history(ctx),
             'machine.html': page_machine(ctx), 'live.html': page_live(ctx)}
    for w in sorted({g.week for g in S.games}):
        pages[f'week-{w}.html'] = page_week(ctx, w)
    for s in L.seasons:
        pages[f'season-{s.year}.html'] = page_season(ctx, s)
    for o in H.owners.values():
        pages[f'{slug(o.id)}.html'] = page_team(ctx, o)
    for name, html in pages.items():
        with open(os.path.join(out_dir, name), 'w', encoding='utf-8') as fh:
            fh.write(html)
    log(f'Wrote {len(pages)} pages to {out_dir}')
    return os.path.join(out_dir, 'index.html')
