# League Network

Turns your ESPN fantasy football league into a sports site: game recaps, previews with betting lines,
power rankings, playoff odds, clinch scenarios, storylines and all-time history.

Everything is plain Python (no packages to install) and the output is a folder of HTML pages
you open in your browser.

## Try it with the sample league

```
python build.py --sample --open
```

## Connect your league

1. Copy `config.example.json` to `config.json`.
2. **leagueId**: open your league on ESPN. It's the number after `leagueId=` in the address bar.
3. **season**: the current season year.
4. **espn_s2** and **swid** (needed for private leagues). These are cookies your browser already has:
   - In Chrome or Edge, log in at espn.com and open your league.
   - Press F12, go to **Application** > **Cookies** > `https://www.espn.com`.
   - Copy the value of `espn_s2` and of `SWID` (including the curly braces) into `config.json`.
   - Treat these like a password: they let anyone read your ESPN account's leagues. Don't share `config.json`.
   - They expire every so often. If the update says ESPN refused access, copy fresh ones.
5. Double-click **update.bat** (or run `python build.py --open`).

Run `update.bat` whenever you want fresh data, e.g. Tuesday morning after the week ends.
Past seasons are downloaded once and cached in `data/raw/`; `python build.py --offline` rebuilds
from that cache without contacting ESPN.

## Publishing the site for the league (free, GitHub Pages)

GitHub rebuilds the site from ESPN on a schedule and hosts it at
`https://<your-github-name>.github.io/FantasyFootball/`. Your ESPN cookies live in GitHub's encrypted
secrets; they are never in the code or the published pages.

One-time setup on github.com, in this repository:

1. **Settings > Secrets and variables > Actions > New repository secret**, and add:
   - `ESPN_LEAGUE_ID` – your league ID
   - `ESPN_S2` – the espn_s2 cookie
   - `ESPN_SWID` – the SWID cookie, including the curly braces
2. **Settings > Pages > Build and deployment > Source: GitHub Actions**.
3. **Actions > Build and publish site > Run workflow** (or just push to `main`).

After that it rebuilds by itself every morning and every 10 minutes during NFL game windows
(`.github/workflows/publish.yml`). The Live page on the published site shows those 10-minute snapshots;
`live.bat` on your computer still gives minute-by-minute updates. Everything else, including the
Playoff Machine, works the same as locally.

Good to know:
- Anyone with the link can see the site (owner names included); search engines are told not to list it.
- When your ESPN cookies expire, the run fails and GitHub emails you. Update the two cookie secrets.
- GitHub pauses scheduled runs after 60 days without a commit; re-enable from the Actions tab.

## Live scores during the week

Double-click **live.bat**. It starts a small server on your computer (only reachable from this
computer, at http://localhost:8765) and opens the **Live** page, which shows:

- every matchup's live score, ESPN's live projected final, and how many starters haven't played yet
- live win probability for each game (vs. its pregame line)
- playoff, bye and title odds re-simulated with the games in progress, next to where they stood
  before the week, plus the biggest movers
- "If it ends now": who would clinch or be eliminated, and the playoff seeds, if today's leaders hold on

It re-pulls ESPN at most once a minute while the page is open. Keep the black window open while
watching; close it to stop. `python live_server.py --offline` replays the last download without calling
ESPN. Run `update.bat` after the week ends to refresh the stories and the rest of the site.

## What's on the site

| Page | What it shows |
| --- | --- |
| Home | Lead story from the latest week, more recaps, storylines, power rankings, odds, awards, next week's lines |
| Scores | Every week: scoreboard, weekly awards, recaps; upcoming week gets full previews |
| Standings | Record, points, streaks, all-play record, luck, playoff odds, clinch tags |
| Power Rankings | Ranked by strength, record and form, with movement and a write-up for each team |
| Odds | Spreads, moneylines and totals; title futures; playoff, bye, seed and last-place odds |
| Playoff Picture | Current or projected bracket; each team's odds with a win vs. loss, "root for" guide |
| Playoff Machine | Pick winners of remaining games and watch odds update live; what each team needs (must-happen results, "clinches if" combinations, win-out status); every possible playoff field ranked most to least likely |
| Season pages | A full recap for every season: how the title was won (or the race so far), how the regular season unfolded, games of the year, season awards, and a write-up for every team |
| History | Season recap cards, champions, all-time standings, record book, head-to-head matrix, past seasons |
| Team pages | Season schedule and results, odds chart over the season, year-by-year history, rivalries |

## How the numbers work

- **Ratings**: each team's points per week, shrunk toward the league average (as if they'd also played
  3 average games) so early-season results don't swing too hard.
- **Lines**: spread = rating difference; win probability uses the league's real week-to-week scoring spread;
  moneylines are fair odds with no house cut.
- **Playoff odds**: the rest of the regular season and the bracket are simulated 10,000 times, using your
  league's playoff size and tiebreaker.
- **Clinched / eliminated**: checked exactly by trying every remaining combination of results (once few
  enough games remain), with every tiebreaker allowed to go either way. Before then, only safe calls are made.
- **Stories** are written from templates. Wording is picked deterministically, so rebuilding gives the
  same text for the same week.

## Files

- `build.py`: command line entry point
- `ffl/espn.py`: ESPN download and data cleanup
- `ffl/model.py`: standings, ratings, lines, simulations, clinch math, power rankings
- `ffl/history.py`: franchise history, head-to-head and records
- `ffl/stories.py`: all the writing templates
- `ffl/recap.py`: full season recaps (season in review / season so far, games of the year, awards, team capsules)
- `ffl/site.py`, `ffl/style.css`: page layouts and styling
- `ffl/sample.py`: the made-up demo league

## Tiebreakers

Seeding follows ESPN's rules (`ffl/tiebreak.py`, mirrored in `ffl/machine.js` for the Playoff Machine):
division winners first (leagues with divisions), then winning percentage, then the league's chosen
tiebreaker followed by the rest of ESPN's order: head-to-head (only if all tied teams met equally often),
points for, division record, points against, coin flip. Ties of three or more are settled one seed at a
time, restarting the sequence each time. Playoff reseeding, multi-week rounds and "higher seed wins a tied
playoff game" are applied in the simulations and the bracket.

The exact clinch math settles head-to-head and division-record tiebreakers from real results. Points-based
tiebreakers depend on points not scored yet, so they're treated as undecided; the Playoff Machine can
optionally assume current point totals hold.

## League loser

The bottom four teams after the regular season play ESPN's consolation ladder: 7 v 8 and 9 v 10 in
Week 14, then the Week 14 winners play each other and the losers play each other in Week 15, and the two
Week 15 losers meet in the last-place game (Weeks 16-17). The loser of that game is the league loser.
The site shows the loser bracket (projected or actual), league-loser odds and futures, a "League losers"
wall on the History page, and league losers in each season recap. Real ESPN results are used once played.

Franchises are tracked by ESPN account. If an owner switches accounts, seasons under the same owner name
are merged automatically (as long as both accounts never appear in the same season).

Not supported yet: exact clinch scenarios for leagues with divisions (their odds and standings do use the
division rules).
