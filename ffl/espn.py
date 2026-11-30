"""Fetch league data from ESPN's fantasy API and normalize it."""
import json
import math
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field

BASE = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl'
VIEWS = ['mTeam', 'mMatchupScore', 'mSettings', 'mStandings']


class FetchError(Exception):
    pass


# ---------------------------------------------------------------- fetching

def _get(url, cookies):
    headers = {'Accept': 'application/json', 'User-Agent': 'fantasy-league-site/1.0'}
    if cookies:
        headers['Cookie'] = cookies
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise FetchError('ESPN refused access (HTTP %d). For a private league, espn_s2 and swid in '
                             'config.json must be filled in and current. See README.md.' % e.code)
        if e.code == 404:
            raise FetchError('ESPN says that league/season does not exist (HTTP 404). Check leagueId.')
        raise FetchError(f'ESPN returned HTTP {e.code}.')
    except urllib.error.URLError as e:
        raise FetchError(f'Could not reach ESPN: {e.reason}')
    except json.JSONDecodeError:
        raise FetchError('ESPN returned something that is not league data (often an expired login cookie).')


def fetch_season(league_id, year, cookies):
    params = '&'.join('view=' + v for v in VIEWS)
    if year >= 2018:
        url = f'{BASE}/seasons/{year}/segments/0/leagues/{league_id}?{params}'
    else:
        url = f'{BASE}/leagueHistory/{league_id}?seasonId={year}&{params}'
    data = _get(url, cookies)
    if isinstance(data, list):
        data = data[0] if data else None
    if not data or 'seasonId' not in data:
        raise FetchError(f'No league data came back for {year}.')
    return data


def fetch_league(cfg, raw_dir, log=print):
    """Download the current season and every previous season into raw_dir/<year>.json.

    Finished seasons that are already cached are not downloaded again."""
    league_id, season, cookies = parse_config(cfg)

    os.makedirs(raw_dir, exist_ok=True)
    log(f'Fetching {season} season for league {league_id}...')
    current = fetch_season(league_id, season, cookies)
    _save(raw_dir, season, current)

    previous = sorted((current.get('status') or {}).get('previousSeasons') or [], reverse=True)
    for year in previous:
        if year == season:
            continue
        path = os.path.join(raw_dir, f'{year}.json')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                cached = json.load(fh)
            if (cached.get('status') or {}).get('isActive') is False:
                continue
        log(f'Fetching {year}...')
        try:
            _save(raw_dir, year, fetch_season(league_id, year, cookies))
        except FetchError as e:
            log(f'  skipped {year}: {e}')


def load_config(path):
    """League settings from environment variables (used by GitHub Actions secrets) or config.json.

    Environment: ESPN_LEAGUE_ID, ESPN_S2, ESPN_SWID, optional ESPN_SEASON. Returns None if neither exists."""
    env = os.environ
    if env.get('ESPN_LEAGUE_ID'):
        return {'leagueId': env['ESPN_LEAGUE_ID'].strip(), 'season': (env.get('ESPN_SEASON') or '').strip() or None,
                'espn_s2': (env.get('ESPN_S2') or '').strip(), 'swid': (env.get('ESPN_SWID') or '').strip()}
    if os.path.exists(path):
        with open(path, encoding='utf-8-sig') as fh:
            return json.load(fh)
    return None


def parse_config(cfg):
    league_id = str(cfg.get('leagueId', '')).strip()
    if not league_id.isdigit():
        raise FetchError('config.json: leagueId must be the number after leagueId= in your ESPN league URL.')
    s2, swid = cfg.get('espn_s2', ''), cfg.get('swid', '')
    cookies = f'espn_s2={s2}; SWID={swid}' if s2 and swid and not s2.startswith('paste') else ''
    season = int(cfg.get('season') or 0) or _default_season()
    return league_id, season, cookies


def fetch_current(cfg, raw_dir):
    """Download just the current season (used by the live watcher) and cache it."""
    league_id, season, cookies = parse_config(cfg)
    data = fetch_season(league_id, season, cookies)
    os.makedirs(raw_dir, exist_ok=True)
    _save(raw_dir, season, data)
    return data


def _default_season():
    import datetime
    now = datetime.date.today()
    return now.year if now.month >= 8 else now.year - 1


def _save(raw_dir, year, data):
    with open(os.path.join(raw_dir, f'{year}.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh)


def load_raw(raw_dir):
    out = {}
    if not os.path.isdir(raw_dir):
        return out
    for name in os.listdir(raw_dir):
        if name.endswith('.json') and name[:-5].isdigit():
            with open(os.path.join(raw_dir, name), encoding='utf-8') as fh:
                out[int(name[:-5])] = json.load(fh)
    return out


# ---------------------------------------------------------------- model

@dataclass(eq=False)
class Team:
    id: int
    name: str
    abbrev: str
    owner: str
    owner_first: str
    owner_id: str
    logo: str
    seed: int
    final_rank: int
    division: int = 0


@dataclass(eq=False)
class Game:
    id: int
    week: int
    home: int
    away: int
    hs: float
    as_: float
    winner: int          # team id, 0 = tie, None = not played yet
    played: bool
    playoff: bool
    tier: str

    def other(self, tid):
        return self.away if tid == self.home else self.home

    def score_of(self, tid):
        return self.hs if tid == self.home else self.as_

    def involves(self, tid):
        return tid in (self.home, self.away)


@dataclass(eq=False)
class Season:
    year: int
    name: str
    reg_weeks: int
    playoff_teams: int
    rounds: int
    seed_rule: str
    teams: list
    games: list
    by_id: dict = field(default_factory=dict)
    last_played_week: int = 0
    reg_done: bool = False
    complete: bool = False
    champion: int = 0
    runner_up: int = 0
    next_week: int = None
    reseed: bool = False
    round_len: dict = field(default_factory=dict)     # playoff round number -> weeks in that round
    divisions: dict = field(default_factory=dict)     # division id -> name

    @property
    def multi_div(self):
        return len(self.divisions) > 1

    def weeks_in(self, week):
        """How many NFL weeks a matchup period covers (playoff rounds can be two weeks long)."""
        return self.round_len.get(week - self.reg_weeks, 1) if week > self.reg_weeks else 1

    @property
    def latest_reg_week(self):
        return min(self.last_played_week, self.reg_weeks)

    def week_games(self, week, played=None):
        return [g for g in self.games if g.week == week and (played is None or g.played == played)]

    def team_games(self, tid):
        return [g for g in self.games if g.involves(tid)]

    def round_of(self, week):
        return week - self.reg_weeks

    def round_name(self, week):
        r, total = week - self.reg_weeks, self.rounds
        if r == total:
            return 'championship'
        if r == total - 1:
            return 'semifinals'
        if r == total - 2:
            return 'quarterfinals'
        return 'first round'


@dataclass(eq=False)
class League:
    name: str
    seasons: list
    sample: bool = False

    @property
    def current(self):
        return self.seasons[-1]

    def season(self, year):
        for s in self.seasons:
            if s.year == year:
                return s
        return None


def normalize(raw):
    year = raw['seasonId']
    settings = raw.get('settings') or {}
    sched = settings.get('scheduleSettings') or {}
    reg_weeks = sched.get('matchupPeriodCount') or 14
    members = {m['id']: m for m in raw.get('members') or []}

    teams = []
    for t in raw.get('teams') or []:
        owner_id = t.get('primaryOwner') or (t.get('owners') or [None])[0] or f'team-{t["id"]}'
        m = members.get(owner_id) or {}
        first, last = (m.get('firstName') or '').strip(), (m.get('lastName') or '').strip()
        owner = ' '.join(x for x in (first, last) if x) or m.get('displayName') or f'Owner of team {t["id"]}'
        name = (t.get('name') or ' '.join(x for x in (t.get('location'), t.get('nickname')) if x)).strip()
        name = name or f'Team {t["id"]}'
        teams.append(Team(
            id=t['id'], name=name, abbrev=t.get('abbrev') or name[:3].upper(), owner=owner,
            owner_first=first or owner.split(' ')[0], owner_id=owner_id, logo=t.get('logo') or '',
            seed=t.get('playoffSeed') or 0,
            final_rank=t.get('rankCalculatedFinal') or t.get('rankFinal') or 0,
            division=t.get('divisionId') or 0))

    by_id = {t.id: t for t in teams}
    games = []
    for g in raw.get('schedule') or []:
        home, away = g.get('home'), g.get('away')
        if not home or not away:          # playoff byes show up as one-sided entries
            continue
        if home.get('teamId') not in by_id or away.get('teamId') not in by_id:
            continue
        result = g.get('winner') or 'UNDECIDED'
        played = result != 'UNDECIDED'
        winner = None
        if played:
            winner = home['teamId'] if result == 'HOME' else away['teamId'] if result == 'AWAY' else 0
        week = g.get('matchupPeriodId') or 0
        games.append(Game(
            id=g.get('id', len(games)), week=week, home=home['teamId'], away=away['teamId'],
            hs=float(home.get('totalPoints') or 0) if played else 0.0,
            as_=float(away.get('totalPoints') or 0) if played else 0.0,
            winner=winner, played=played, playoff=week > reg_weeks,
            tier=g.get('playoffTierType') or 'NONE'))
    games.sort(key=lambda x: (x.week, x.id))

    playoff_teams = min(sched.get('playoffTeamCount') or 4, len(teams)) or 1
    rounds = max(1, math.ceil(math.log2(max(2, playoff_teams))))
    S = Season(year=year, name=settings.get('name') or 'Fantasy League', reg_weeks=reg_weeks,
               playoff_teams=playoff_teams, rounds=rounds,
               seed_rule=sched.get('playoffSeedingRule') or 'TOTAL_POINTS_SCORED',
               teams=teams, games=games, by_id=by_id)
    S.reseed = bool(sched.get('playoffReseed'))
    default_len = sched.get('playoffMatchupPeriodLength') or 1
    by_round = sched.get('playoffMatchupPeriodLengthByRound') or {}
    S.round_len = {r: int(by_round.get(str(r)) or default_len) for r in range(1, rounds + 1)}
    used = {t.division for t in teams}
    names = {d.get('id'): d.get('name') or f'Division {d.get("id")}' for d in sched.get('divisions') or []}
    S.divisions = {d: names.get(d, f'Division {d}') for d in sorted(used)}

    S.last_played_week = max((g.week for g in games if g.played), default=0)
    reg = [g for g in games if not g.playoff]
    S.reg_done = bool(reg) and all(g.played for g in reg)
    unplayed = [g.week for g in games if not g.played]
    S.next_week = min(unplayed) if unplayed else None

    title_games = [g for g in games if g.playoff and g.played and g.tier == 'WINNERS_BRACKET'
                   and g.week == reg_weeks + rounds]
    inactive = (raw.get('status') or {}).get('isActive') is False
    r1 = next((t for t in teams if t.final_rank == 1), None)
    r2 = next((t for t in teams if t.final_rank == 2), None)
    if r1 and (inactive or title_games):
        S.champion, S.runner_up = r1.id, (r2.id if r2 else 0)
    elif len(title_games) == 1 and title_games[0].winner:
        g = title_games[0]
        S.champion, S.runner_up = g.winner, g.other(g.winner)
    S.complete = bool(S.champion)
    return S


def build_league(raws, sample=False):
    seasons = [normalize(raws[y]) for y in sorted(raws)]
    seasons = [s for s in seasons if s.teams]
    if not seasons:
        raise FetchError('No usable seasons found.')
    merge_owner_accounts(seasons)
    return League(name=seasons[-1].name, seasons=seasons, sample=sample)


def merge_owner_accounts(seasons):
    """Treat ESPN accounts with the same owner name as one franchise (someone who switched accounts),
    as long as those accounts never appear in the same season. The newest account id is kept."""
    by_name = {}
    for S in seasons:
        for t in S.teams:
            by_name.setdefault(t.owner.strip().lower(), {}).setdefault(t.owner_id, set()).add(S.year)
    alias = {}
    for accounts in by_name.values():
        if len(accounts) < 2:
            continue
        years = [y for ys in accounts.values() for y in ys]
        if len(years) != len(set(years)):          # two accounts in one season: different people
            continue
        keep = max(accounts, key=lambda a: max(accounts[a]))
        for a in accounts:
            if a != keep:
                alias[a] = keep
    for S in seasons:
        for t in S.teams:
            t.owner_id = alias.get(t.owner_id, t.owner_id)
