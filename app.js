(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var API = ((document.querySelector('meta[name="hub-api"]') || {}).content || '').replace(/\/+$/, '');
  var app = document.getElementById('app');

  // small DOM helper: text always goes in as text, never as HTML
  function h(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function show(nodes) { app.textContent = ''; nodes.forEach(function (n) { app.appendChild(n); }); }

  // ---- a waveform that is unique to the name
  function xmur3(s) {
    var i, hh = 1779033703 ^ s.length;
    for (i = 0; i < s.length; i++) { hh = Math.imul(hh ^ s.charCodeAt(i), 3432918353); hh = hh << 13 | hh >>> 19; }
    return function () { hh = Math.imul(hh ^ hh >>> 16, 2246822507); hh = Math.imul(hh ^ hh >>> 13, 3266489909); return (hh ^= hh >>> 16) >>> 0; };
  }
  function wave(name, bars, cls, w, ht) {
    var r = xmur3(name), f1 = 1 + r() % 5, f2 = 2 + r() % 7, f3 = 5 + r() % 9;
    var p1 = (r() % 256) / 40, p2 = (r() % 256) / 40, p3 = (r() % 256) / 40, gid = 'g' + r() % 99999;
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'wave ' + cls); svg.setAttribute('viewBox', '0 0 ' + w + ' ' + ht); svg.setAttribute('aria-hidden', 'true');
    var defs = document.createElementNS(NS, 'defs'), grad = document.createElementNS(NS, 'linearGradient');
    [['id', gid], ['gradientUnits', 'userSpaceOnUse'], ['x1', '0'], ['y1', '0'], ['x2', String(w)], ['y2', '0']].forEach(function (a) { grad.setAttribute(a[0], a[1]); });
    [['0', '#00A7C7'], ['.5', '#6A3DE8'], ['1', '#D6218F']].forEach(function (s) {
      var st = document.createElementNS(NS, 'stop'); st.setAttribute('offset', s[0]); st.setAttribute('stop-color', s[1]); grad.appendChild(st);
    });
    defs.appendChild(grad); svg.appendChild(defs);
    var g = document.createElementNS(NS, 'g'); g.setAttribute('fill', 'url(#' + gid + ')');
    var step = w / bars, bw = step * 0.62;
    for (var i = 0; i < bars; i++) {
      var x = i / (bars - 1);
      var v = Math.abs(Math.sin(f1 * x * Math.PI + p1) * .55 + Math.sin(f2 * x * Math.PI + p2) * .3 + Math.sin(f3 * x * Math.PI + p3) * .15);
      var env = Math.pow(Math.sin(Math.PI * (.08 + .84 * x)), .6);
      var bh = Math.max(ht * .06, ht * Math.min(1, v) * env * .95);
      var rect = document.createElementNS(NS, 'rect');
      rect.setAttribute('x', (i * step).toFixed(1)); rect.setAttribute('y', ((ht - bh) / 2).toFixed(1));
      rect.setAttribute('width', bw.toFixed(1)); rect.setAttribute('height', bh.toFixed(1)); rect.setAttribute('rx', (bw / 2).toFixed(1));
      rect.style.setProperty('--i', i); g.appendChild(rect);
    }
    svg.appendChild(g); return svg;
  }

  function slab(text) {
    var btn = h('button', { type: 'button', text: 'Copy' });
    btn.addEventListener('click', function () {
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(text).then(function () {
        btn.textContent = 'Copied'; setTimeout(function () { btn.textContent = 'Copy'; }, 1400);
      }, function () {});
    });
    return h('div', { 'class': 'slab' }, [h('code', {}, [h('span', { 'class': 'ps', text: 'PS\u266b \u276f' }), text]), btn]);
  }

  function size(n) { return n < 1024 ? n + ' bytes' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB'; }
  function day(ts) { return new Date(ts * 1000).toISOString().slice(0, 10); }
  function ghUser(login) { return h('a', { href: 'https://github.com/' + encodeURIComponent(login), text: login }); }

  function get(path) {
    return fetch(API + path).then(function (r) {
      return r.json().then(function (j) { return { ok: r.ok, status: r.status, json: j }; });
    });
  }
  function problem(text) {
    show([h('h1', { 'class': 'name', text: 'Something went wrong' }), h('p', { 'class': 'error', text: text }),
      h('p', {}, [h('a', { href: '#/', text: 'Back to the bag list' })])]);
  }
  function notSetUp() {
    if (API) return false;
    problem('This site doesn\u2019t know where the hub server is yet. Set it in the hub-api line of index.html.');
    return true;
  }

  // ---- pages
  function home() {
    document.title = 'PowerSound Hub';
    if (notSetUp()) return;
    show([h('p', { 'class': 'empty', text: 'Loading\u2026' })]);
    get('/api/bags').then(function (res) {
      if (!res.ok || !Array.isArray(res.json)) throw new Error('bad answer');
      var bags = res.json;
      var list = h('ul', { 'class': 'mods' });
      bags.forEach(function (b) {
        var li = h('li', {}, [wave(b.name, 32, '', 192, 56),
          h('div', {}, [h('h3', {}, [h('a', { href: '#/bags/' + encodeURIComponent(b.name), text: b.name }), h('span', { 'class': 'ver', text: b.version })]),
            h('p', { text: b.description.replace(/\s+/g, ' ').slice(0, 140) })]),
          h('div', { 'class': 'meta' }, ['by ', ghUser(b.owner), h('br'), b.downloads.toLocaleString() + ' downloads'])]);
        li.dataset.t = (b.name + ' ' + b.owner + ' ' + b.description).toLowerCase();
        list.appendChild(li);
      });
      var none = h('p', { 'class': 'empty', text: 'Nothing matches your search.' }); none.hidden = true;
      var search = h('input', { type: 'search', 'aria-label': 'Search bags', placeholder: 'Search by name, description or author' });
      search.addEventListener('input', function () {
        var q = search.value.toLowerCase().trim(), n = 0;
        Array.prototype.forEach.call(list.children, function (li) { var s = li.dataset.t.indexOf(q) > -1; li.hidden = !s; if (s) n++; });
        none.hidden = n > 0;
      });
      show([wave('powersound', 72, 'hero', 960, 110), h('h1', { text: 'Bags for PowerSound' }),
        h('p', { 'class': 'lede', text: 'Instruments, drum kits and shell commands made by other PowerSound users.' }),
        slab('publish path/to/your.psbag'),
        h('p', { 'class': 'note', text: 'Run this in the PowerSound shell. It signs you in with GitHub and uploads your bag here.' }),
        search, bags.length ? list : h('p', { 'class': 'empty', text: 'No bags yet. Publish the first one.' }), none]);
    }).catch(function () { problem('Can\u2019t reach the hub server right now. Try again in a minute.'); });
  }

  function detail(name) {
    document.title = name + ' - PowerSound Hub';
    if (notSetUp()) return;
    show([h('p', { 'class': 'empty', text: 'Loading\u2026' })]);
    get('/api/bags/' + encodeURIComponent(name)).then(function (res) {
      if (res.status === 404) return problem('There is no bag called ' + name + '.');
      if (!res.ok) throw new Error('bad answer');
      var b = res.json, url = API + '/files/' + encodeURIComponent(b.name) + '.psbag';
      var rows = [['Author', ghUser(b.owner)], ['Version', b.version], ['Updated', day(b.updated)], ['Size', size(b.size)],
        ['Downloads', b.downloads.toLocaleString()]];
      if (b.scripts.length) rows.push(['Scripts', b.scripts.join(', ')]);
      if (b.sounds.length) rows.push(['Sounds', b.sounds.join(', ')]);
      rows.push(['SHA-256', h('span', { 'class': 'hash', text: b.sha256 })]);
      var dl = h('dl');
      rows.forEach(function (r) { dl.appendChild(h('dt', { text: r[0] })); dl.appendChild(h('dd', {}, [r[1]])); });
      show([wave(b.name, 64, 'banner', 960, 150), h('h1', { 'class': 'name', text: b.name }),
        b.description ? h('p', { 'class': 'about', text: b.description }) : h('p', { 'class': 'note', text: 'The author didn\u2019t write a description.' }),
        h('h2', { text: 'Install' }), slab('bag install ' + b.name),
        h('div', { 'class': 'actions' }, [h('a', { 'class': 'btn', href: url, text: 'Download ' + b.name + '.psbag' }), h('a', { 'class': 'btn alt', href: '#/', text: 'All bags' })]),
        h('h2', { text: 'Details' }), dl]);
    }).catch(function () { problem('Can\u2019t reach the hub server right now. Try again in a minute.'); });
  }

  function route() {
    var m = /^#\/bags\/([a-z0-9][a-z0-9_-]*)$/.exec(location.hash);
    window.scrollTo(0, 0);
    if (m) detail(m[1]); else home();
  }
  window.addEventListener('hashchange', route);
  route();
})();
