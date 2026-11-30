import hashlib
import html
import math

NUMWORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight',
            'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen']


def esc(s):
    return html.escape('' if s is None else str(s), quote=True)


def stable_hash(*parts):
    digest = hashlib.md5('|'.join(map(str, parts)).encode('utf-8')).hexdigest()
    return int(digest[:12], 16)


def pick(options, *key):
    """Deterministic choice so a story reads the same every time the site is rebuilt."""
    return options[stable_hash(*key) % len(options)]


def phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def half(x):
    return round(x * 2) / 2


def moneyline(p):
    p = min(max(p, 0.005), 0.995)
    if p >= 0.5:
        v = round(100 * p / (1 - p) / 5) * 5
        return 'EVEN' if v <= 100 else f'-{v}'
    v = round(100 * (1 - p) / p / 5) * 5
    return 'EVEN' if v <= 100 else f'+{v}'


def pct(p, sure=False):
    """Simulation percentages never claim certainty unless `sure` (math-verified)."""
    if p is None:
        return '-'
    if p >= 1:
        return '100%' if sure else '>99%'
    if p <= 0:
        return '0%' if sure else '<1%'
    if p >= 0.995:
        return '>99%'
    if p < 0.005:
        return '<1%'
    return f'{round(p * 100)}%'


def signed_pct(d):
    v = round(d * 100)
    if v == 0:
        return '-'
    return f'+{v}' if v > 0 else f'{v}'


def ordinal(n):
    n = int(n)
    if 10 <= n % 100 <= 20:
        suf = 'th'
    else:
        suf = {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f'{n}{suf}'


def numword(n):
    return NUMWORDS[n] if 0 <= n < len(NUMWORDS) else str(n)


def f1(x):
    return f'{x:.1f}'


def f2(x):
    return f'{x:.2f}'


def record(w, l, t=0):
    return f'{w}-{l}-{t}' if t else f'{w}-{l}'


def slug(owner_id):
    return 'team-' + hashlib.md5(str(owner_id).encode('utf-8')).hexdigest()[:8]


def team_href(team):
    return f'{slug(team.owner_id)}.html'


def tlink(team):
    return f'<a class="tm" href="{team_href(team)}">{esc(team.name)}</a>'


def badge(team, size=''):
    hue = stable_hash(team.owner_id) % 360
    abbr = esc((team.abbrev or team.name[:3]).upper()[:4])
    fallback = f'<span class="badge {size}" style="--h:{hue}">{abbr}</span>'
    if team.logo:
        return (f'<span class="logo-wrap {size}"><img class="logo" src="{esc(team.logo)}" alt="" loading="lazy" '
                f'referrerpolicy="no-referrer" onerror="this.parentNode.classList.add(\'nologo\')">{fallback}</span>')
    return fallback
