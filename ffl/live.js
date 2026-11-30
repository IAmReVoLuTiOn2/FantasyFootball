/* Live score watcher page: polls the local live server (live_server.py) and renders scores and odds. */
(function () {
  'use strict';
  var POLL_MS = 60000;
  var timer = null, tick = null, nextAt = 0, data = null;

  function $(id) { return document.getElementById(id); }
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
  function delta(a, b, badIfUp) {
    var d = Math.round((b - a) * 100);
    if (!d) return '<span class="dim">–</span>';
    var good = badIfUp ? d < 0 : d > 0;
    return '<span class="' + (good ? 'pos' : 'neg') + '">' + (d > 0 ? '▲' : '▼') + Math.abs(d) + '</span>';
  }
  function T(id) { return data.teams[id]; }
  function tlink(id) { return '<a href="' + T(id).href + '">' + esc(T(id).name) + '</a>'; }

  function side(g, s, p, isHome) {
    var lead = g.status !== 'pre' && s.pts >= (isHome ? g.away.pts : g.home.pts);
    var left = s.left == null ? '' : (s.left ? s.left + ' left' : 'done');
    return '<div class="lv-side' + (g.status === 'final' && p > 0.5 ? ' win' : '') + (lead && g.status === 'live' ? ' lead' : '') + '">' +
      T(s.id).badge + '<div class="lv-name">' + tlink(s.id) + '<small>' + esc(T(s.id).record) +
      (g.status !== 'final' ? ' · proj ' + s.proj.toFixed(1) + (left ? ' · ' + left : '') : '') + '</small></div>' +
      '<b class="lv-pts">' + (g.status === 'pre' ? '–' : s.pts.toFixed(1)) + '</b></div>';
  }

  function gameCard(g) {
    var ph = g.p_home, pa = 1 - ph;
    var chip = g.status === 'final' ? '<span class="chip">Final</span>' :
      g.status === 'live' ? '<span class="chip live">● Live</span>' : '<span class="chip">Not started</span>';
    return '<div class="card lv-game">' +
      '<div class="lv-top">' + chip + '<span class="dim">Pregame ' + esc(T(g.away.id).abbrev) + ' ' + pct(1 - g.p_home_pre) +
      ' · ' + esc(T(g.home.id).abbrev) + ' ' + pct(g.p_home_pre) + '</span></div>' +
      side(g, g.away, pa, false) + side(g, g.home, ph, true) +
      '<div class="lv-wp"><span>' + pct(pa, g.status === 'final') + '</span><span class="lv-bar"><i style="width:' +
      (pa * 100).toFixed(1) + '%"></i></span><span>' + pct(ph, g.status === 'final') + '</span></div>' +
      '<div class="lv-wp-label dim">Win probability</div></div>';
  }

  function render() {
    var d = data;
    $('lv-title').textContent = d.label + ' live';
    var html = '';
    var games = d.games.slice().sort(function (a, b) {
      var o = { live: 0, pre: 1, final: 2 };
      return (o[a.status] - o[b.status]) || (Math.abs(a.p_home - 0.5) - Math.abs(b.p_home - 0.5));
    });
    html += '<div class="lv-games">' + games.map(gameCard).join('') + '</div>';

    var e = d.ends_now;
    if (e) {
      var bits = [];
      e.clinch.forEach(function (t) { bits.push('<li><span class="chip good">Clinches playoffs</span> ' + tlink(t) + '</li>'); });
      e.bye.forEach(function (t) { bits.push('<li><span class="chip good">Clinches bye</span> ' + tlink(t) + '</li>'); });
      e.elim.forEach(function (t) { bits.push('<li><span class="chip bad">Eliminated</span> ' + tlink(t) + '</li>'); });
      var field = e.standings.map(function (t, i) {
        return '<span class="pm-seed"><i>' + (i + 1) + '</i>' + T(t).badge + '<span>' + esc(T(t).abbrev) + '</span></span>';
      }).join('');
      html += '<section class="sec"><div class="sec-h"><h2>If it ends now</h2></div><div class="card">' +
        (bits.length ? '<ul class="lv-ends">' + bits.join('') + '</ul>' : '<p class="dim">No one clinches or is eliminated if the current leaders hold on.</p>') +
        '<div class="lv-field"><small>Playoff seeds if it ends now</small><div class="pm-seeds">' + field + '</div></div></div></section>';
    }

    var hasLoser = d.odds.length && d.odds[0].now.loser != null;
    var rows = d.odds.map(function (o) {
      var sure = o.clinched || o.eliminated;
      return '<tr><td><div class="tcell">' + T(o.id).badge + '<div>' + tlink(o.id) + '<small>' + esc(T(o.id).record) + '</small></div></div></td>' +
        (d.reg_done ? '' : '<td class="num dim">' + pct(o.pre.po, sure) + '</td><td class="num"><b>' + pct(o.now.po, sure) + '</b></td><td class="num">' + delta(o.pre.po, o.now.po) + '</td>') +
        (d.byes && !d.reg_done ? '<td class="num">' + pct(o.now.bye) + '</td>' : '') +
        '<td class="num dim">' + pct(o.pre.title) + '</td><td class="num"><b>' + pct(o.now.title) + '</b></td><td class="num">' + delta(o.pre.title, o.now.title) + '</td>' +
        (hasLoser ? '<td class="num dim">' + pct(o.pre.loser) + '</td><td class="num"><b>' + pct(o.now.loser) + '</b></td><td class="num">' +
          delta(o.pre.loser, o.now.loser, true) + '</td>' : '') + '</tr>';
    }).join('');
    var head = '<tr><th>Team</th>' + (d.reg_done ? '' : '<th>Playoffs before</th><th>Now</th><th>Δ</th>') +
      (d.byes && !d.reg_done ? '<th>Bye now</th>' : '') + '<th>Title before</th><th>Now</th><th>Δ</th>' +
      (hasLoser ? '<th>League loser before</th><th>Now</th><th>Δ</th>' : '') + '</tr>';
    var movers = d.odds.slice().sort(function (a, b) {
      return Math.abs(b.now.po - b.pre.po) - Math.abs(a.now.po - a.pre.po);
    }).filter(function (o) { return Math.abs(o.now.po - o.pre.po) >= 0.03; }).slice(0, 3);
    var moverTxt = movers.length && !d.reg_done ? '<p class="lv-movers">Biggest movers: ' + movers.map(function (o) {
      return tlink(o.id) + ' ' + pct(o.pre.po) + ' → ' + pct(o.now.po);
    }).join(' · ') + '</p>' : '';
    html += '<section class="sec"><div class="sec-h"><h2>Odds, live</h2></div>' + moverTxt +
      '<div class="tbl-wrap"><table class="tbl lv-odds"><thead>' + head + '</thead><tbody>' + rows + '</tbody></table></div>' +
      '<p class="note">“Before” is the start of the week. “Now” re-runs 10,000 simulations with each game in progress ' +
      'played out from its live score and ESPN’s live projection; the less left to play, the less can change. ' +
      'Every tiebreaker and the playoff format are applied as on the Odds page.</p></section>';
    $('lv-body').innerHTML = html;
  }

  // 'server' (live_server.py on this computer) or 'static' (published site: live.json)
  var source = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname) ? null : 'static';

  function updatedText(d) {
    if (!d.updated_iso) return esc(d.updated);
    var t = new Date(d.updated_iso);
    var mins = Math.max(0, Math.round((Date.now() - t.getTime()) / 60000));
    var clock = t.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    var day = t.toDateString() === new Date().toDateString() ? '' : ' ' + t.toLocaleDateString([], { weekday: 'short' });
    return esc(clock + day) + (mins < 1 ? ' (just now)' : mins < 120 ? ' (' + mins + ' min ago)' : '');
  }

  function setStatus() {
    if (!data) return;
    var secs = Math.max(0, Math.round((nextAt - Date.now()) / 1000));
    var tail;
    if (!data.any_live) tail = ' · all games final';
    else if (source === 'static') tail = ' · refreshes about every 10 minutes during games';
    else tail = ' · next update in ' + secs + 's';
    $('lv-status').innerHTML = (data.offline ? '<span class="chip">Replay of last download</span> ' : '') +
      'Updated ' + updatedText(data) + tail;
  }

  function setHelp(visible) {
    var h = $('lv-help');      // replaced once scores render
    if (h) h.hidden = !visible;
  }

  function show(d) {
    setHelp(false);
    $('lv-error').innerHTML = d.error ? '<div class="lv-err">Couldn’t refresh from ESPN: ' + esc(d.error) +
      (d.games ? ' Showing the last scores that loaded.' : '') + '</div>' : '';
    if (d.games) { data = d; render(); }
    nextAt = Date.now() + POLL_MS;
    setStatus();
    timer = setTimeout(function () { load(false); }, POLL_MS);
  }

  function getJSON(url) {
    return fetch(url, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  function load(force) {
    clearTimeout(timer);
    var staticUrl = 'live.json?t=' + Date.now();
    var attempt = source === 'static' ? getJSON(staticUrl)
      : getJSON('/api/live' + (force ? '?force=1' : '')).then(function (d) { source = 'server'; return d; })
          .catch(function () { return getJSON(staticUrl).then(function (d) { source = 'static'; return d; }); });
    attempt.then(show).catch(function () {
      if (data) {
        // already showing scores: keep them, say so, and try again later
        $('lv-status').innerHTML = 'Updated ' + updatedText(data) + ' · couldn’t refresh, retrying';
        timer = setTimeout(function () { load(false); }, POLL_MS);
        return;
      }
      setHelp(true);
      $('lv-status').textContent = 'Not connected';
    });
  }

  $('lv-refresh').addEventListener('click', function () { load(true); });
  tick = setInterval(setStatus, 1000);
  if (location.protocol === 'file:') {
    setHelp(true);
    $('lv-status').textContent = 'Not connected';
  } else {
    load(false);
  }
})();
