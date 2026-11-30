"""A made-up 10-team league shaped exactly like ESPN's API output, for trying the site out."""
import random

PEOPLE = [
    ('Jordan', 'Reyes', 'Gridiron Goblins', 'GOB'),
    ('Priya', 'Natarajan', 'Fourth & Forever', '4TH'),
    ('Marcus', 'Bell', 'Waiver Wire Bandits', 'WWB'),
    ('Tess', 'Okafor', 'Bench Mob', 'MOB'),
    ('Devin', 'Huang', 'Kicker Conspiracy', 'KCK'),
    ('Riley', 'Maddox', 'Turf Toe Titans', 'TTT'),
    ('Sam', 'Castellano', 'Hail Mary Hooligans', 'HMH'),
    ('Avery', 'Lindqvist', 'Sunday Scaries', 'SUN'),
    ('Chris', 'Abernathy', 'Taco Tuesday FC', 'TACO'),
    ('Morgan', 'Feld', 'Pylon Pirates', 'PYL'),
]
RENAMES = {(2, 2022): ('For Whom The Bell Tolls', 'BELL'), (2, 2023): ('For Whom The Bell Tolls', 'BELL'),
           (7, 2022): ('Monday Night Meltdown', 'MNM')}
YEARS = [2022, 2023, 2024, 2025, 2026]
REG_WEEKS, PLAYOFF_TEAMS = 14, 6
CURRENT_YEAR, CURRENT_PLAYED = 2026, 12


def _schedule(n, weeks, rng):
    order = list(range(n))
    rng.shuffle(order)
    rounds = []
    arr = order[:]
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = arr[i], arr[n - 1 - i]
            pairs.append((a, b) if r % 2 else (b, a))
        rounds.append(pairs)
        arr.insert(1, arr.pop())
    out = []
    for w in range(weeks):
        p = rounds[w % (n - 1)]
        out.append([(b, a) for a, b in p] if w >= n - 1 else p)
    return out


def generate():
    rng = random.Random(20261129)
    n = len(PEOPLE)
    skill = [rng.gauss(0, 6) for _ in PEOPLE]
    members = [{'id': '{SAMPLE-%04d}' % i, 'firstName': p[0], 'lastName': p[1],
                'displayName': (p[0][0] + p[1]).lower()} for i, p in enumerate(PEOPLE)]
    out = {}
    for year in YEARS:
        mu = [114 + s + rng.gauss(0, 5) for s in skill]
        played_through = CURRENT_PLAYED if year == CURRENT_YEAR else 99
        sched, gid = [], 1
        wins, pf = [0.0] * n, [0.0] * n

        def score(i):
            return round(max(45.0, rng.gauss(mu[i], 23)), 2)

        def add(week, h, a, tier='NONE', play=True):
            nonlocal gid
            hs = as_ = 0.0
            result = 'UNDECIDED'
            if play:
                hs, as_ = score(h), score(a)
                result = 'HOME' if hs > as_ else 'AWAY' if as_ > hs else 'TIE'
            sched.append({'id': gid, 'matchupPeriodId': week, 'playoffTierType': tier, 'winner': result,
                          'home': {'teamId': h + 1, 'totalPoints': hs},
                          'away': {'teamId': a + 1, 'totalPoints': as_}})
            gid += 1
            return (h if hs >= as_ else a), hs, as_

        for wi, pairs in enumerate(_schedule(n, REG_WEEKS, rng)):
            week = wi + 1
            for h, a in pairs:
                play = week <= played_through
                w, hs, as_ = add(week, h, a, play=play)
                if play:
                    wins[w] += 1
                    pf[h] += hs
                    pf[a] += as_

        order = sorted(range(n), key=lambda i: (-wins[i], -pf[i]))
        final_rank = {}
        if year != CURRENT_YEAR:
            s = order[:PLAYOFF_TEAMS]
            w45 = add(15, s[3], s[4], 'WINNERS_BRACKET')[0]
            w36 = add(15, s[2], s[5], 'WINNERS_BRACKET')[0]
            for bye in (s[0], s[1]):
                sched.append({'id': gid, 'matchupPeriodId': 15, 'playoffTierType': 'WINNERS_BRACKET',
                              'winner': 'UNDECIDED', 'home': {'teamId': bye + 1, 'totalPoints': 0}})
                gid += 1
            f1 = add(16, s[0], w45, 'WINNERS_BRACKET')[0]
            f2 = add(16, s[1], w36, 'WINNERS_BRACKET')[0]
            hi, lo = sorted([f1, f2], key=order.index)
            champ = add(17, hi, lo, 'WINNERS_BRACKET')[0]
            runner = lo if champ == hi else hi
            semi_losers = sorted([x for x in (s[0], w45, s[1], w36) if x not in (f1, f2)], key=order.index)
            qf_losers = sorted([x for x in s[2:] if x not in (w45, w36)], key=order.index)
            ranked = [champ, runner] + semi_losers + qf_losers + order[PLAYOFF_TEAMS:]
            final_rank = {t: k + 1 for k, t in enumerate(ranked)}

        teams = []
        for i, p in enumerate(PEOPLE):
            name, abbrev = RENAMES.get((i, year), (p[2], p[3]))
            teams.append({'id': i + 1, 'name': name, 'abbrev': abbrev, 'owners': [members[i]['id']],
                          'primaryOwner': members[i]['id'], 'playoffSeed': order.index(i) + 1,
                          'rankCalculatedFinal': final_rank.get(i, 0)})
        out[year] = {
            'seasonId': year,
            'settings': {'name': 'The Commissioner’s Cup',
                         'scheduleSettings': {'matchupPeriodCount': REG_WEEKS, 'playoffTeamCount': PLAYOFF_TEAMS,
                                              'playoffSeedingRule': 'TOTAL_POINTS_SCORED'}},
            'status': {'currentMatchupPeriod': CURRENT_PLAYED + 1 if year == CURRENT_YEAR else 17,
                       'isActive': year == CURRENT_YEAR,
                       'previousSeasons': [y for y in YEARS if y < year]},
            'members': members, 'teams': teams, 'schedule': sched,
        }
    return out
