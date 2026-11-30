/* Playoff Machine: pick results, re-simulate, and solve exact clinch scenarios in the browser,
   using the league's full ESPN tiebreaker rules (same logic as ffl/tiebreak.py). */
(function () {
  'use strict';
  var D = window.PM_DATA;
  if (!D) return;

  var N = D.teams.length, G = D.games.length, SP = D.spots;
  var SIMS = 20000;
  var EXACT_MAX = 14;      // enumerate every outcome when this many games (or fewer) are still open
  var SEARCH_MAX = 14;     // look for "clinches if" combinations when this many (or fewer) are open
  var MAX_COMBO = 3;       // longest "clinches if" combination we look for

  var SIZE = 2; while (SIZE < SP) SIZE *= 2;
  var BYES = SP >= 2 ? SIZE - SP : 0;
  var SLOTS = [1];
  while (SLOTS.length < SIZE) {
    var m = SLOTS.length * 2 + 1, next = [];
    SLOTS.forEach(function (s) { next.push(s, m - s); });
    SLOTS = next;
  }

  var picks = new Uint8Array(G);   // 0 = open, 1 = home wins, 2 = away wins
  var mode = 'strict';             // how points-based tiebreakers are treated in the exact math
  var showAllFields = false;
  var lastFields = [];

  // ------------------------------------------------------------ helpers
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pct(p, sure) {
    if (p >= 1) return sure ? '100%' : '>99%';
    if (p <= 0) return sure ? '0%' : '<1%';
    if (p >= 0.995) return '>99%';
    if (p < 0.005) return '<1%';
    return Math.round(p * 100) + '%';
  }
  function ordinal(n) {
    var s = ['th', 'st', 'nd', 'rd'], v = n % 100;
    return n + (s[(v - 20) % 10] || s[v] || s[0]);
  }
  function team(i) { return D.teams[i]; }
  function tname(i) { return '<a href="' + team(i).href + '">' + esc(team(i).name) + '</a>'; }
  function tbadge(i) { return team(i).badge; }
  function rngFactory(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function gaussFactory(rand) {
    var spare = null;
    return function () {
      if (spare !== null) { var s = spare; spare = null; return s; }
      var u = 0, v = 0;
      while (!u) u = rand();
      while (!v) v = rand();
      var r = Math.sqrt(-2 * Math.log(u)), th = 2 * Math.PI * v;
      spare = r * Math.sin(th);
      return r * Math.cos(th);
    };
  }

  // ------------------------------------------------------------ tiebreaker engine
  var KEYS = ['wins', 'gp', 'pf', 'pa', 'hw', 'hg', 'dw', 'dg'];
  function baseStats() {
    return {
      wins: Float64Array.from(D.w0), gp: Float64Array.from(D.gp0), pf: Float64Array.from(D.pf0),
      pa: Float64Array.from(D.pa0), hw: Float64Array.from(D.hw), hg: Float64Array.from(D.hg),
      dw: Float64Array.from(D.dw0), dg: Float64Array.from(D.dg0)
    };
  }
  function copyInto(dst, src) { KEYS.forEach(function (k) { dst[k].set(src[k]); }); }
  function cloneStats(src) { var o = {}; KEYS.forEach(function (k) { o[k] = src[k].slice(); }); return o; }
  function applyResult(T, h, a, res, hs, as) {
    T.wins[h] += res; T.wins[a] += 1 - res; T.gp[h]++; T.gp[a]++;
    T.pf[h] += hs; T.pf[a] += as; T.pa[h] += as; T.pa[a] += hs;
    T.hw[h * N + a] += res; T.hw[a * N + h] += 1 - res; T.hg[h * N + a]++; T.hg[a * N + h]++;
    if (D.div[h] === D.div[a]) { T.dw[h] += res; T.dw[a] += 1 - res; T.dg[h]++; T.dg[a]++; }
  }
  function winPct(T, a) { return T.gp[a] ? T.wins[a] / T.gp[a] : 0; }

  function values(T, crit, cands, coin) {
    var out = {}, i, j;
    if (crit === 'h2h') {
      var cnt = null;
      for (i = 0; i < cands.length; i++) for (j = i + 1; j < cands.length; j++) {
        var c = T.hg[cands[i] * N + cands[j]];
        if (cnt === null) cnt = c; else if (c !== cnt) return null;   // unequal meetings: skip h2h
      }
      if (!cnt) return null;
      cands.forEach(function (a) {
        var w = 0, g = 0;
        cands.forEach(function (b) { if (b !== a) { w += T.hw[a * N + b]; g += T.hg[a * N + b]; } });
        out[a] = g ? w / g : 0.5;
      });
      return out;
    }
    if (crit === 'pf') { cands.forEach(function (a) { out[a] = Math.round(T.pf[a] * 1e4); }); return out; }
    if (crit === 'pa') { cands.forEach(function (a) { out[a] = Math.round(T.pa[a] * 1e4); }); return out; }
    if (crit === 'div') {
      if (!D.multi) return null;
      cands.forEach(function (a) { out[a] = T.dg[a] ? T.dw[a] / T.dg[a] : 0; });
      return out;
    }
    if (crit === 'coin') { cands.forEach(function (a) { out[a] = coin ? coin() : -a; }); return out; }
    return null;
  }

  function narrow(T, cands, unknown, coin) {
    for (var s = 0; s < D.seq.length; s++) {
      var crit = D.seq[s];
      if (unknown && unknown.indexOf(crit) >= 0) return { cands: cands, crit: crit, stuck: true };
      var v = values(T, crit, cands, coin);
      if (!v) continue;
      var best = -Infinity;
      cands.forEach(function (a) { if (v[a] > best) best = v[a]; });
      cands = cands.filter(function (a) { return v[a] === best; });
      if (cands.length === 1) return { cands: cands, crit: crit, stuck: false };
    }
    return { cands: cands.slice(0, 1), crit: 'coin', stuck: false };
  }

  function groups(T, idxs) {
    var s = idxs.slice().sort(function (a, b) { return winPct(T, b) - winPct(T, a); });
    var out = [], i = 0;
    while (i < s.length) {
      var j = i;
      while (j < s.length && winPct(T, s[j]) === winPct(T, s[i])) j++;
      out.push(s.slice(i, j));
      i = j;
    }
    return out;
  }

  function orderSubset(T, idxs, coin) {
    var out = [];
    groups(T, idxs).forEach(function (grp) {
      var rem = grp.slice();
      while (rem.length) {
        if (rem.length === 1) { out.push(rem.pop()); break; }
        var pick = narrow(T, rem, null, coin).cands[0];
        out.push(pick);
        rem.splice(rem.indexOf(pick), 1);
      }
    });
    return out;
  }

  function seedOrder(T, coin) {
    var all = [];
    for (var i = 0; i < N; i++) all.push(i);
    if (!D.multi) return orderSubset(T, all, coin);
    var divs = Array.from(new Set(D.div)).sort(), winners = [];
    divs.forEach(function (d) {
      winners.push(orderSubset(T, all.filter(function (a) { return D.div[a] === d; }), coin)[0]);
    });
    return orderSubset(T, winners, coin).concat(orderSubset(T, all.filter(function (a) { return winners.indexOf(a) < 0; }), coin));
  }

  // best (lo) and worst (hi) possible seed for each team when `unknown` criteria could go any way
  function ranges(T, unknown) {
    var lo = new Int32Array(N).fill(1e9), hi = new Int32Array(N).fill(-1), start = 0;
    var all = [];
    for (var i = 0; i < N; i++) all.push(i);
    groups(T, all).forEach(function (grp) {
      if (grp.length === 1) { lo[grp[0]] = hi[grp[0]] = start; start++; return; }
      var seen = {}, size = grp.length, base = start;
      (function explore(rem) {
        var key = rem.slice().sort(function (a, b) { return a - b; }).join(',');
        if (seen[key]) return;
        seen[key] = 1;
        var p = base + size - rem.length;
        if (rem.length === 1) { var a = rem[0]; lo[a] = Math.min(lo[a], p); hi[a] = Math.max(hi[a], p); return; }
        var r = narrow(T, rem.slice().sort(function (a, b) { return a - b; }), unknown, null);
        var choices = r.stuck ? r.cands : r.cands.slice(0, 1);
        choices.forEach(function (c) {
          lo[c] = Math.min(lo[c], p); hi[c] = Math.max(hi[c], p);
          explore(rem.filter(function (x) { return x !== c; }));
        });
      })(grp.slice());
      start += grp.length;
    });
    return { lo: lo, hi: hi };
  }

  function runBracket(seeded, play) {
    var spots = seeded.length;
    if (spots < 2) return { champ: seeded[0], finalists: [] };
    var seedOf = {};
    seeded.forEach(function (t, i) { seedOf[t] = i; });
    var slots = SLOTS.map(function (s) { return s <= spots ? seeded[s - 1] : -1; });
    var rnd = 1, finalists = [];
    while (slots.length > 1) {
      if (slots.length === 2) finalists = slots.filter(function (x) { return x >= 0; });
      var nx = [];
      for (var k = 0; k < slots.length; k += 2) {
        var a = slots[k], b = slots[k + 1];
        if (a < 0 || b < 0) { nx.push(a < 0 ? b : a); continue; }
        nx.push(play(a, b, rnd, seedOf));
      }
      if (D.reseed && nx.length > 2) {
        nx.sort(function (x, y) { return seedOf[x] - seedOf[y]; });
        var paired = [];
        for (var q = 0; q < nx.length / 2; q++) paired.push(nx[q], nx[nx.length - 1 - q]);
        nx = paired;
      }
      slots = nx;
      rnd++;
    }
    return { champ: slots[0], finalists: finalists };
  }

  // bottom four: 7v8 & 9v10; winners meet and losers meet; the two round-2 losers play for last place
  function runLadder(bottom, play) {
    var seedOf = {};
    bottom.forEach(function (t, i) { seedOf[t] = i; });
    function game(a, b, rnd) { var w = play(a, b, rnd, seedOf); return [w, w === a ? b : a]; }
    var r1 = game(bottom[0], bottom[1], 1), r2 = game(bottom[2], bottom[3], 1);
    var r3 = game(r1[0], r2[0], 2), r4 = game(r1[1], r2[1], 2);
    return game(r3[1], r4[1], 3)[1];
  }

  // ------------------------------------------------------------ Monte Carlo with picks
  function simulate() {
    var rand = rngFactory(20261129), gauss = gaussFactory(rand);
    var mu = D.mu, sd = D.sd;
    var po = new Float64Array(N), bye = new Float64Array(N), title = new Float64Array(N), last = new Float64Array(N);
    var loser = new Float64Array(N);
    var seeds = new Float64Array(N * SP);
    var fields = new Map();
    var base = baseStats(), T = cloneStats(base), hw = new Uint8Array(G);
    function play(a, b, rnd, seedOf) {
      var L = D.roundLen[rnd - 1] || 1, f = Math.sqrt(L);
      var sa = mu[a] * L + sd * f * gauss(), sb = mu[b] * L + sd * f * gauss();
      if (sa === sb) return seedOf[a] < seedOf[b] ? a : b;
      return sa > sb ? a : b;
    }
    for (var s = 0; s < SIMS; s++) {
      copyInto(T, base);
      for (var i = 0; i < G; i++) {
        var g = D.games[i], sh = mu[g.h] + sd * gauss(), sa = mu[g.a] + sd * gauss(), pk = picks[i];
        if ((pk === 1 && sh < sa) || (pk === 2 && sh >= sa)) { var tmp = sh; sh = sa; sa = tmp; if (pk === 2 && sh === sa) sa += 0.01; }
        hw[i] = sh >= sa ? 1 : 0;
        applyResult(T, g.h, g.a, hw[i], sh, sa);
      }
      var order = seedOrder(T, rand);
      for (var k = 0; k < N; k++) {
        var t = order[k];
        if (k < SP) { seeds[t * SP + k]++; po[t]++; }
        if (k < BYES) bye[t]++;
      }
      last[order[N - 1]]++;
      var top = order.slice(0, SP);
      var fkey = top.slice().sort(function (a, b) { return a - b; }).join(',');
      var f = fields.get(fkey);
      if (!f) { f = { n: 0, teams: fkey.split(',').map(Number), seedings: new Map() }; fields.set(fkey, f); }
      f.n++;
      var skey = top.join(',');
      var sg = f.seedings.get(skey);
      if (!sg) { sg = { n: 0, order: top, mask: Array.prototype.join.call(hw, '') }; f.seedings.set(skey, sg); }
      sg.n++;
      if (SP >= 2) title[runBracket(top, play).champ]++;
      if (D.ladder) loser[runLadder(order.slice(N - 4), play)]++;
    }
    var res = { po: [], bye: [], title: [], last: [], seeds: [], loser: [] };
    for (var x = 0; x < N; x++) {
      res.po.push(po[x] / SIMS); res.bye.push(bye[x] / SIMS); res.title.push(title[x] / SIMS); res.last.push(last[x] / SIMS);
      res.loser.push(loser[x] / SIMS);
      var row = [];
      for (var y = 0; y < SP; y++) row.push(seeds[x * SP + y] / SIMS);
      res.seeds.push(row);
    }
    res.fields = Array.from(fields.values()).sort(function (a, b) { return b.n - a.n; }).map(function (f) {
      var best = null;
      f.seedings.forEach(function (v) { if (!best || v.n > best.n) best = v; });
      return { p: f.n / SIMS, teams: f.teams, order: best.order, mask: best.mask, seedP: best.n / f.n };
    });
    return res;
  }

  // ------------------------------------------------------------ exact enumeration
  // For every combination of open results: which teams are in no matter how undecided tiebreakers
  // go (worst), and which could be in if they go their way (best).
  function enumerate() {
    if (D.multi) return { multi: true };
    var free = [];
    for (var i = 0; i < G; i++) if (!picks[i]) free.push(i);
    var n = free.length;
    if (n > EXACT_MAX) return null;
    var unknown = mode === 'strict' ? ['pf', 'pa', 'coin'] : ['coin'];
    var base = baseStats();
    for (var j = 0; j < G; j++) {
      if (picks[j]) applyResult(base, D.games[j].h, D.games[j].a, picks[j] === 1 ? 1 : 0, 0, 0);
    }
    var M = 1 << n;
    var worst = new Int32Array(M), best = new Int32Array(M), bworst = new Int32Array(M), bbest = new Int32Array(M);
    var prob = new Float64Array(M);
    var T = cloneStats(base);
    for (var mask = 0; mask < M; mask++) {
      copyInto(T, base);
      var p = 1;
      for (var f = 0; f < n; f++) {
        var g = D.games[free[f]], hwin = (mask >> f) & 1;
        applyResult(T, g.h, g.a, hwin, 0, 0);
        p *= hwin ? g.p : 1 - g.p;
      }
      prob[mask] = p;
      var r = ranges(T, unknown), wb = 0, bb = 0, wy = 0, by = 0;
      for (var t = 0; t < N; t++) {
        if (r.lo[t] < SP) bb |= 1 << t;
        if (r.hi[t] < SP) wb |= 1 << t;
        if (r.lo[t] < BYES) by |= 1 << t;
        if (r.hi[t] < BYES) wy |= 1 << t;
      }
      worst[mask] = wb; best[mask] = bb; bworst[mask] = wy; bbest[mask] = by;
    }
    return { free: free, n: n, M: M, worst: worst, best: best, bworst: bworst, bbest: bbest, prob: prob };
  }

  function lit(E, f, homeWins) {
    var g = D.games[E.free[f]];
    return { f: f, v: homeWins ? 1 : 0, g: g, w: homeWins ? g.h : g.a, l: homeWins ? g.a : g.h, p: homeWins ? g.p : 1 - g.p };
  }

  function allMatch(E, fixedMask, fixedVal, test) {
    var freeBits = (E.M - 1) & ~fixedMask;
    var s = freeBits;
    while (true) {
      if (!test(fixedVal | s)) return false;
      if (s === 0) break;
      s = (s - 1) & freeBits;
    }
    return true;
  }

  function analyze(E, t) {
    var bit = 1 << t, n = E.n, M = E.M;
    var any = false, all = true, anyBye = false, allBye = true;
    var seen = new Int8Array(n * 2);
    for (var mask = 0; mask < M; mask++) {
      if (E.best[mask] & bit) {
        any = true;
        for (var f = 0; f < n; f++) seen[f * 2 + ((mask >> f) & 1)] = 1;
      }
      if (!(E.worst[mask] & bit)) all = false;
      if (E.bbest[mask] & bit) anyBye = true;
      if (!(E.bworst[mask] & bit)) allBye = false;
    }
    var out = { status: all ? 'in' : any ? 'alive' : 'out', bye: BYES ? (allBye ? 'in' : anyBye ? 'alive' : 'out') : 'none',
                must: [], combos: [], winOut: null, tieOnly: false, searched: false };
    if (out.status !== 'alive') return out;

    for (var f2 = 0; f2 < n; f2++) {
      if (seen[f2 * 2 + 1] && !seen[f2 * 2]) out.must.push(lit(E, f2, true));
      if (seen[f2 * 2] && !seen[f2 * 2 + 1]) out.must.push(lit(E, f2, false));
    }
    var everClean = false;
    for (var m2 = 0; m2 < M && !everClean; m2++) if (E.worst[m2] & bit) everClean = true;
    out.tieOnly = !everClean;

    var ownMask = 0, ownVal = 0;
    for (var f3 = 0; f3 < n; f3++) {
      var g = D.games[E.free[f3]];
      if (g.h === t) { ownMask |= 1 << f3; ownVal |= 1 << f3; } else if (g.a === t) ownMask |= 1 << f3;
    }
    if (ownMask) {
      if (allMatch(E, ownMask, ownVal, function (mk) { return E.worst[mk] & bit; })) out.winOut = 'in';
      else if (allMatch(E, ownMask, ownVal, function (mk) { return E.best[mk] & bit; })) out.winOut = 'tiebreak';
      else out.winOut = 'help';
    }

    if (n > SEARCH_MAX) return out;
    out.searched = true;
    var rel = [];
    for (var f4 = 0; f4 < n; f4++) {
      var b = 1 << f4;
      for (var m3 = 0; m3 < M; m3++) {
        if (m3 & b) continue;
        if (((E.worst[m3] ^ E.worst[m3 | b]) & bit) || ((E.best[m3] ^ E.best[m3 | b]) & bit)) { rel.push(f4); break; }
      }
    }
    var lits = [];
    rel.forEach(function (f5) { lits.push(lit(E, f5, true), lit(E, f5, false)); });
    var found = [];
    function covered(set) {
      return found.some(function (fs) {
        return fs.every(function (a) { return set.some(function (b2) { return a.f === b2.f && a.v === b2.v; }); });
      });
    }
    function test(set) {
      var fm = 0, fv = 0;
      for (var i = 0; i < set.length; i++) {
        var L = set[i], fb = 1 << L.f;
        if (fm & fb) return false;
        fm |= fb; if (L.v) fv |= fb;
      }
      return allMatch(E, fm, fv, function (mk) { return E.worst[mk] & bit; });
    }
    var budget = 400000;
    for (var size = 1; size <= MAX_COMBO; size++) {
      (function rec(start, set) {
        if (budget-- <= 0) return;
        if (set.length === size) {
          if (!covered(set) && test(set)) found.push(set.slice());
          return;
        }
        for (var i = start; i < lits.length; i++) {
          if (set.some(function (s2) { return s2.f === lits[i].f; })) continue;
          set.push(lits[i]); rec(i + 1, set); set.pop();
        }
      })(0, []);
    }
    out.combos = found.map(function (set) {
      var p = 1; set.forEach(function (L) { p *= L.p; });
      return { set: set, p: p };
    }).sort(function (a, b) { return b.p - a.p; });
    return out;
  }

  // ------------------------------------------------------------ rendering
  function litText(L, t) {
    var wk = ' <span class="dim">(Wk ' + L.g.week + ')</span>';
    if (L.w === t) return 'Beat ' + tname(L.l) + wk;
    if (L.l === t) return 'Lose to ' + tname(L.w) + wk;
    return tname(L.w) + ' beat ' + tname(L.l) + wk;
  }

  // first tiebreaker the exact math can't settle in the current mode
  function undecidedLabel() {
    for (var i = 0; i < D.seq.length; i++) {
      var c = D.seq[i];
      if (c === 'coin' || (mode === 'strict' && (c === 'pf' || c === 'pa'))) return D.labels[c];
    }
    return D.labels.coin;
  }

  function renderGames() {
    var weeks = {};
    D.games.forEach(function (g, i) { (weeks[g.week] = weeks[g.week] || []).push(i); });
    var html = '';
    Object.keys(weeks).sort(function (a, b) { return a - b; }).forEach(function (w) {
      html += '<div class="pm-week"><h3>Week ' + w + '</h3>';
      weeks[w].forEach(function (i) {
        var g = D.games[i], pk = picks[i];
        function btn(side, ti, p) {
          var cls = pk === 0 ? '' : (pk === side ? ' on' : ' off');
          return '<button type="button" class="pm-t' + cls + '" data-g="' + i + '" data-s="' + side + '">' + tbadge(ti) +
            '<span class="nm">' + esc(team(ti).name) + '</span><span class="pr">' + Math.round(p * 100) + '%</span></button>';
        }
        html += '<div class="pm-game">' + btn(2, g.a, 1 - g.p) + '<span class="pm-at">@</span>' + btn(1, g.h, g.p) + '</div>';
      });
      html += '</div>';
    });
    document.getElementById('pm-games').innerHTML = html;
    var open = 0; for (var i = 0; i < G; i++) if (!picks[i]) open++;
    document.getElementById('pm-count').textContent = (G - open) + ' of ' + G + ' games picked';
  }

  function chip(a) {
    if (!a) return '';
    if (a.bye === 'in') return '<span class="chip good">Clinched bye</span>';
    if (a.status === 'in') return '<span class="chip good">Clinched</span>';
    if (a.status === 'out') return '<span class="chip bad">Eliminated</span>';
    return '';
  }

  function render() {
    renderGames();
    var sim = simulate();
    var E = enumerate();
    var exact = E && !E.multi;
    var A = [];
    for (var t = 0; t < N; t++) A.push(exact ? analyze(E, t) : null);

    var w = D.wins.slice(), l = D.losses.slice(), left = new Array(N).fill(0);
    D.games.forEach(function (g, i) {
      if (picks[i] === 1) { w[g.h]++; l[g.a]++; } else if (picks[i] === 2) { w[g.a]++; l[g.h]++; } else { left[g.h]++; left[g.a]++; }
    });
    var pfRank = [];
    for (var q = 0; q < N; q++) pfRank.push(q);
    pfRank.sort(function (a, b) { return D.pf0[b] - D.pf0[a]; });
    var order = [];
    for (var i = 0; i < N; i++) order.push(i);
    order.sort(function (a, b) { return (sim.po[b] - sim.po[a]) || (w[b] - w[a]) || (sim.title[b] - sim.title[a]); });

    var rows = order.map(function (t2, k) {
      var a = A[t2], sure = a && a.status !== 'alive', byeSure = a && a.bye !== 'alive';
      var rec = w[t2] + '-' + l[t2] + (D.ties[t2] ? '-' + D.ties[t2] : '');
      return '<tr' + (k === SP - 1 ? ' class="cut"' : '') + '><td><div class="tcell">' + tbadge(t2) + '<div>' + tname(t2) +
        '</div></div></td><td class="num">' + rec + (left[t2] ? ' <span class="dim">(' + left[t2] + ' left)</span>' : '') +
        '</td><td class="num dim">' + D.pf0[t2].toFixed(1) + '</td><td class="num"><b>' + pct(sim.po[t2], sure) + '</b></td>' +
        (BYES ? '<td class="num">' + pct(sim.bye[t2], byeSure) + '</td>' : '') +
        '<td class="num">' + pct(sim.title[t2]) + '</td>' +
        (D.ladder ? '<td class="num">' + pct(sim.loser[t2]) + '</td>' : '') + '<td>' + chip(a) + '</td></tr>';
    }).join('');
    document.getElementById('pm-table').innerHTML = '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Team</th><th>Record</th>' +
      '<th title="Points for so far (a tiebreaker)">PF</th><th>Playoffs</th>' + (BYES ? '<th>Bye</th>' : '') +
      '<th>Title</th>' + (D.ladder ? '<th title="Chance of losing the last-place game">Loser</th>' : '') +
      '<th></th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
      '<p class="note">Sorted by playoff odds; the dashed line marks the last playoff spot. Odds come from ' +
      SIMS.toLocaleString() + ' simulations that apply every tiebreaker' + (D.reseed ? ', reseed the bracket each round' : '') +
      (D.roundLen.some(function (x) { return x > 1; }) ? ' and play multi-week rounds as combined totals' : '') + '.</p>';

    var needs = order.map(function (t3) {
      var a = A[t3], body = '';
      var head = '<div class="sc-top">' + tname(t3) + '<span class="dim">' + pct(sim.po[t3], a && a.status !== 'alive') + ' to make it</span></div>';
      if (E && E.multi) {
        body = '<p class="dim">Exact scenarios aren’t available for leagues with divisions yet; odds above still apply every rule.</p>';
      } else if (!a) {
        body = '<p class="dim">Exact scenarios appear once ' + EXACT_MAX + ' or fewer games are left open. ' +
          'Pick some results to narrow it down.</p>';
      } else if (a.status === 'in') {
        body = '<p><span class="chip good">Clinched a playoff spot</span>' +
          (a.bye === 'in' ? ' <span class="chip good">Clinched a bye</span>' : a.bye === 'out' ? ' <span class="dim">No bye possible.</span>' : '') + '</p>';
      } else if (a.status === 'out') {
        body = '<p><span class="chip bad">Eliminated</span> No combination of results gets them in' +
          (mode === 'current' ? ' (with points tiebreakers as they stand)' : '') + '.</p>';
      } else {
        var parts = [], tie = undecidedLabel();
        if (a.winOut === 'in') parts.push('<p><b class="good">Controls its own destiny:</b> win out and they’re in.</p>');
        else if (a.winOut === 'tiebreak') parts.push('<p><b>Win out</b> and they’re in only if the ' + tie + ' tiebreaker goes their way.</p>');
        else if (a.winOut === 'help') parts.push('<p><b class="bad">Needs help:</b> even winning out isn’t enough on its own.</p>');
        if (a.tieOnly) parts.push('<p class="dim">Every path in runs through a tiebreaker (' + tie + ').</p>');
        if (a.tieOnly || a.winOut === 'tiebreak') {
          var r = pfRank.indexOf(t3) + 1;
          parts.push('<p class="dim">Points for so far: ' + D.pf0[t3].toFixed(1) + ' (' + ordinal(r) + ' in the league).</p>');
        }
        if (a.must.length) {
          parts.push('<div class="pm-list"><small>Must happen</small><ul>' + a.must.map(function (L) {
            return '<li>' + litText(L, t3) + '</li>';
          }).join('') + '</ul></div>');
        }
        if (a.combos.length) {
          parts.push('<div class="pm-list"><small>Clinches if' + (mode === 'current' ? ' (points order holds)' : '') +
            '</small><ul>' + a.combos.slice(0, 5).map(function (c) {
            return '<li><span>' + c.set.map(function (L) { return litText(L, t3); }).join(' <b>and</b> ') +
              '</span><span class="num dim">' + pct(c.p) + ' likely</span></li>';
          }).join('') + '</ul>' + (a.combos.length > 5 ? '<p class="dim">+' + (a.combos.length - 5) + ' more ways</p>' : '') + '</div>');
        } else if (a.searched && !a.tieOnly) {
          parts.push('<p class="dim">No short list of results guarantees a spot; it takes several things breaking their way, ' +
            'or a tiebreaker.</p>');
        } else if (!a.searched) {
          parts.push('<p class="dim">Pick a few more results to see exact clinching combinations.</p>');
        }
        body = parts.join('');
      }
      return '<div class="card pm-need">' + head + body + '</div>';
    }).join('');
    document.getElementById('pm-needs').innerHTML = needs;

    lastFields = sim.fields;
    renderFields();
  }

  function renderFields() {
    var fields = lastFields;
    var shown = showAllFields ? fields : fields.slice(0, 10);
    var html = '<p class="note">' + fields.length + ' different playoff field' + (fields.length === 1 ? '' : 's') +
      ' came up in ' + SIMS.toLocaleString() + ' simulations. Seeds show each field’s most common order. ' +
      '“Load” fills in one set of results that produced it (points tiebreakers can still flip it).</p><ol class="pm-fields">';
    shown.forEach(function (f, k) {
      var seeds = f.order.map(function (t, i) {
        return '<span class="pm-seed"><i>' + (i + 1) + '</i>' + tbadge(t) + '<span>' + esc(team(t).abbrev) + '</span></span>';
      }).join('');
      var w = Math.max(f.p / fields[0].p, 0.01) * 100;
      html += '<li><div class="pm-f-top"><span class="rk">' + (k + 1) + '</span><span class="pm-f-p">' + pct(f.p) + '</span>' +
        '<span class="bar"><i style="width:' + w.toFixed(1) + '%"></i></span>' +
        '<button type="button" class="pm-load" data-f="' + k + '">Load</button></div><div class="pm-seeds">' + seeds + '</div></li>';
    });
    html += '</ol>';
    if (fields.length > 10) {
      html += '<button type="button" class="pm-more" data-act="fields">' + (showAllFields ? 'Show top 10' : 'Show all ' + fields.length) + '</button>';
    }
    document.getElementById('pm-fields').innerHTML = html;
  }

  // ------------------------------------------------------------ state & events
  function saveHash() {
    var s = Array.prototype.map.call(picks, function (v) { return v === 1 ? 'h' : v === 2 ? 'a' : '-'; }).join('');
    var clean = /^-*$/.test(s) && mode === 'strict';
    history.replaceState(null, '', clean ? location.pathname : '#p=' + s + (mode === 'current' ? '&m=c' : ''));
  }
  function loadHash() {
    var m = /#p=([ha-]+)/.exec(location.hash);
    if (m && m[1].length === G) {
      for (var i = 0; i < G; i++) picks[i] = m[1][i] === 'h' ? 1 : m[1][i] === 'a' ? 2 : 0;
    }
    if (/[&#]m=c/.test(location.hash)) {
      mode = 'current';
      var r = document.querySelector('input[name="pm-mode"][value="current"]');
      if (r) r.checked = true;
    }
  }

  var pending = false;
  function update() {
    saveHash();
    if (pending) return;
    pending = true;
    requestAnimationFrame(function () { pending = false; render(); });
  }

  document.addEventListener('change', function (e) {
    if (e.target.name === 'pm-mode') { mode = e.target.value; update(); }
  });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.g !== undefined) {
      var i = +b.dataset.g, s = +b.dataset.s;
      picks[i] = picks[i] === s ? 0 : s;
      update();
    } else if (b.dataset.act === 'reset') {
      picks.fill(0); update();
    } else if (b.dataset.act === 'favorites') {
      D.games.forEach(function (g, i) { picks[i] = g.p >= 0.5 ? 1 : 2; }); update();
    } else if (b.dataset.act === 'random') {
      D.games.forEach(function (g, i) { picks[i] = Math.random() < g.p ? 1 : 2; }); update();
    } else if (b.dataset.act === 'fields') {
      showAllFields = !showAllFields; renderFields();
    } else if (b.classList.contains('pm-load')) {
      var f = lastFields[+b.dataset.f];
      for (var j = 0; j < G; j++) picks[j] = f.mask[j] === '1' ? 1 : 2;
      update();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  });

  loadHash();
  render();
})();
