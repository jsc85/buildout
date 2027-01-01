(function () {
  const D = JSON.parse(document.getElementById('d').textContent);
  const K = Math.cos(40.72 * Math.PI / 180);
  const $ = (id) => document.getElementById(id);
  const fmt$ = (v) => {
    const a = Math.abs(v);
    if (a >= 1e9) return '$' + (v / 1e9).toFixed(2) + 'B';
    if (a >= 1e6) return '$' + (v / 1e6).toFixed(a >= 1e8 ? 0 : 1) + 'M';
    if (a >= 1e3) return '$' + Math.round(v / 1e3) + 'K';
    return '$' + Math.round(v);
  };
  const fmtN = (v) => Math.round(v).toLocaleString('en-US');
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

  function toPath(geom) {
    const p = new Path2D();
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const poly of geom) for (const ring of poly) {
      for (let i = 0; i < ring.length; i += 2) {
        const x = ring[i] * K, y = -ring[i + 1];
        if (i === 0) p.moveTo(x, y); else p.lineTo(x, y);
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
      }
      p.closePath();
    }
    return { p, b: [x0, y0, x1, y1] };
  }

  // ---- data
  const sites = D.sites.map((r, i) => {
    const g = toPath(r[0]);
    return {
      i, path: g.p, b: g.b, block: r[1], lot: r[2], addr: r[3], owner: r[4], desc: r[5],
      hood: D.hoods[r[6]], zone: D.zones[r[7]], redev: !!r[8], hist: r[9] ? D.hists[r[9] - 1] : null,
      area: r[10], billed: r[11], stories: r[12], cap: r[13], caph: r[14], pot: r[15], poth: r[16],
      gap: r[17], gaph: r[18], cat: r[19], pub: !!r[20], yr: r[21], basis: r[22] || '', dist: r[23] || '', noh: !!r[24], far: r[25], sen: !!r[26], potb: r[27], gapb: r[28], bnote: r[29] || '', rzu: r[30], rzp: r[31], rzb: r[32] || '', rzd: r[33], rzs: r[34] || '', rzf: !!r[35], ward: r[36] || 0, jcra: r[37] || 0, lr: !!r[38],
      key: (r[3] + ' ' + r[4]).toLowerCase(),
    };
  });
  const zoning = D.outlines.zoning.map((z) => ({ ...toPath(z[0]), zone: z[1], redev: !!z[2] }));
  // Dec 8, 2026: OpenStreetMap street centerlines; major always, minor once zoomed in; clipped to the city's land
  const STJ = (() => { try { return JSON.parse(document.getElementById('st').textContent); } catch (e) { return {}; } })();
  const stPath = (ls) => { const p = new Path2D(); for (const r of ls || []) for (let i = 0; i < r.length; i += 2) { const x = r[i] * K, y = -r[i + 1]; i ? p.lineTo(x, y) : p.moveTo(x, y); } return p; };
  const ST_MAJ = stPath(STJ.major), ST_MIN = stPath(STJ.minor);
  const landClip = new Path2D(); for (const z of zoning) landClip.addPath(z.p);
  let S0 = null;
  const hist = D.outlines.historic.map((h) => ({ ...toPath(h[0]), name: h[1] }));
  const wards = (D.outlines.wards || []).map((w, k) => ({ ...toPath(w[0]), name: w[1], n: k + 1 }));
  const wsel = $('f-ward');
  wards.forEach((w) => { const o = document.createElement('option'); o.value = w.n; o.textContent = w.name; wsel.appendChild(o); });
  let world = [Infinity, Infinity, -Infinity, -Infinity];
  for (const z of zoning) {
    world = [Math.min(world[0], z.b[0]), Math.min(world[1], z.b[1]), Math.max(world[2], z.b[2]), Math.max(world[3], z.b[3])];
  }

  // zone filter options, sorted by name
  const zsel = $('f-zone');
  [...new Set(sites.map((s) => s.zone))].sort((a, b) => a.localeCompare(b)).forEach((z) => {
    const o = document.createElement('option'); o.value = z; o.textContent = z; zsel.appendChild(o);
  });

  // static notes
  $('n-rate').textContent = '$' + D.summary.city_rate.toFixed(2);
  $('n-unit').textContent = '$' + fmtN(D.summary.unit_tax) + ' a year';
  let h0 = 0, h1 = 0;
  for (const s of sites) if (s.hist) { h0 += s.gap; h1 += s.gaph; }
  $('n-h0').textContent = fmt$(h0); $('n-h1').textContent = fmt$(h1);

  // ---- state
  const st = { view: 'cur', vac: true, und: true, pub: false, his: true, bon: false, metric: 'psf', zone: '', ward: 0, wl: false, lr: false, q: '', tab: 'sites', sel: null };
  try { const t = localStorage.getItem('jcbg-tab'); if (t === 'zones') st.tab = 'zones'; } catch (e) {}
  let shown = [], breaks = [];
  const gapOf = (s) => (st.view === 'rz' ? s.rzu : (st.bon ? s.gapb : (st.his ? s.gaph : s.gap)));
  const potOf = (s) => (st.view === 'rz' ? s.rzp : (st.bon ? s.potb : (st.his ? s.poth : s.pot)));
  const valOf = (s) => (st.metric === 'psf' ? gapOf(s) / s.area : gapOf(s));

  function filter() {
    shown = sites.filter((s) =>
      (s.cat === 0 ? st.vac : (s.cat === 1 ? st.und : st.view === 'rz')) && (st.pub || !s.pub || (st.view === 'rz' && s.rzf)) && gapOf(s) > 0 &&
      (!st.zone || s.zone === st.zone) && (!st.ward || s.ward === st.ward) && (!st.q || s.key.includes(st.q)));
    const v = shown.map(valOf).sort((a, b) => a - b);
    const q = (p) => (v.length ? v[Math.min(v.length - 1, Math.floor(p * v.length))] : 0);
    breaks = [q(0.3), q(0.5), q(0.7), q(0.85), q(0.95)];
  }
  const colorIdx = (v) => { let k = 0; while (k < 5 && v > breaks[k]) k++; return k; };

  // ---- canvas
  const cv = $('map'), ctx = cv.getContext('2d');
  const hit = document.createElement('canvas').getContext('2d');
  let view = { s: 1, tx: 0, ty: 0 }, W = 0, H = 0, dpr = 1;

  function fit(b, pad) {
    const bw = b[2] - b[0], bh = b[3] - b[1];
    const s = Math.min((W - 2 * pad) / Math.max(bw, 1), (H - 2 * pad) / Math.max(bh, 1));
    view.s = s; view.tx = (W - bw * s) / 2 - b[0] * s; view.ty = (H - bh * s) / 2 - b[1] * s;
    if (S0 == null) S0 = s;
  }
  function resize() {
    dpr = window.devicePixelRatio || 1;
    const r = cv.getBoundingClientRect();
    const first = !W;
    W = r.width; H = r.height;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    if (first) fit(world, 16);
    draw();
  }

  let raf = 0;
  function draw() { if (!raf) raf = requestAnimationFrame(() => { raf = 0; paint(); }); }
  function paint() {
    const colors = ['--c0', '--c1', '--c2', '--c3', '--c4', '--c5'].map(css);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = css('--panel'); ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.setTransform(dpr * view.s, 0, 0, dpr * view.s, dpr * view.tx, dpr * view.ty);
    const px = 1 / view.s;
    // visible world bbox
    const vb = [-view.tx / view.s, -view.ty / view.s, (W - view.tx) / view.s, (H - view.ty) / view.s];
    const vis = (b) => b[2] >= vb[0] && b[0] <= vb[2] && b[3] >= vb[1] && b[1] <= vb[3];
    ctx.fillStyle = css('--land'); ctx.strokeStyle = css('--land-line'); ctx.lineWidth = px;
    for (const z of zoning) if (vis(z.b)) { ctx.fill(z.path || z.p); ctx.stroke(z.p); }
    ctx.save(); ctx.clip(landClip); ctx.strokeStyle = css('--street'); ctx.lineCap = 'round'; ctx.lineJoin = 'round';   // land, then streets, then lots
    if (S0 != null && view.s > S0 * 1.3) { ctx.lineWidth = 0.8 * px; ctx.stroke(ST_MIN); }
    ctx.lineWidth = 1.5 * px; ctx.stroke(ST_MAJ); ctx.restore();
    for (const s of shown) if (vis(s.b)) { ctx.fillStyle = colors[colorIdx(valOf(s))]; ctx.fill(s.path); }
    if (view.s > 0.6) { ctx.strokeStyle = css('--panel'); ctx.lineWidth = 0.6 * px; for (const s of shown) if (vis(s.b)) ctx.stroke(s.path); }
    ctx.strokeStyle = css('--hist'); ctx.lineWidth = 2 * px; ctx.setLineDash([5 * px, 3 * px]);
    for (const h of hist) if (vis(h.b)) ctx.stroke(h.p);
    ctx.setLineDash([]);
    if (st.wl || st.ward) {
      ctx.strokeStyle = css('--ward');
      for (const w of wards) if ((st.wl || w.n === st.ward) && vis(w.b)) { ctx.lineWidth = (w.n === st.ward ? 3 : 1.5) * px; ctx.stroke(w.p); }
      if (st.wl && view.s > 0.02) {
        ctx.fillStyle = css('--ward'); ctx.font = `600 ${13 * px}px system-ui, sans-serif`; ctx.textAlign = 'center';
        for (const w of wards) if (vis(w.b)) ctx.fillText(w.name, (w.b[0] + w.b[2]) / 2, (w.b[1] + w.b[3]) / 2);
      }
    }
    if (st.sel) { ctx.strokeStyle = css('--sel'); ctx.lineWidth = 3 * px; ctx.stroke(st.sel.path); }
  }

  function legend() {
    const colors = ['--c0', '--c1', '--c2', '--c3', '--c4', '--c5'];
    const lab = (v) => (st.metric === 'psf' ? '$' + (v >= 10 ? Math.round(v) : v.toFixed(1)) : fmt$(v));
    $('legend').innerHTML =
      `<div>${st.metric === 'psf' ? 'Realistic tax gain per sq ft of land, per year' : 'Realistic tax gain per lot, per year'}</div>` +
      `<div class="ramp">${colors.map((c) => `<i style="background:var(${c})"></i>`).join('')}</div>` +
      `<div class="ticks"><span></span>${breaks.map((b) => `<span>${lab(b)}</span>`).join('')}</div>` +
      `<div class="key"><em><span class="sw"></span>Historic district</em><em><span class="sw2"></span>Other land</em>${st.wl || st.ward ? '<em><span class="sw3"></span>Ward boundary</em>' : ''}</div>`;
  }

  function stats() {
    let tot = 0, vac = 0;
    for (const s of shown) { const g = gapOf(s); tot += g; if (s.cat === 0) vac += g; }
    $('st-gap').textContent = fmt$(tot);
    $('st-gap-l').textContent = st.view === 'rz' ? 'more per year if rezoned (beyond current zoning)' : 'realistic additional property tax per year';
    $('st-pct').textContent = Math.round((100 * tot) / D.summary.billed_total) + '%';
    $('st-pct-l').textContent = 'of the ' + fmt$(D.summary.billed_total) + ' billed in 2026';
    $('st-n').textContent = fmtN(shown.length);
    $('st-vac').textContent = tot ? Math.round((100 * vac) / tot) + '%' : '–';
  }

  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const pills = (s) =>
    (s.cat === 0 ? '<span class="pill p-vac">Vacant</span>' : s.cat === 1 ? '<span class="pill p-und">Underbuilt</span>' : '<span class="pill p-pub">Built out under current zoning</span>') +
    (s.hist ? '<span class="pill p-his">Historic</span>' : '') + (s.pub && !(st.view === 'rz' && s.rzf) ? '<span class="pill p-pub">Public/exempt</span>' : '') + (st.view === 'rz' && s.rzf ? '<span class="pill p-his">Public land, rezoning candidate</span>' : '') + (s.lr ? '<span class="pill p-pub">Retail, 20+ yr leases (discounted)</span>' : '') + (s.jcra === 1 ? '<span class="pill p-his">Redevelopment agency land</span>' : s.jcra === 2 ? '<span class="pill p-his">NJ Transit land</span>' : s.jcra === 3 ? '<span class="pill p-his">Public land, always shown</span>' : '') + (s.noh ? '<span class="pill p-pub">No housing</span>' : '') + (s.sen ? '<span class="pill p-his">Senior only</span>' : '');

  function list() {
    const el = $('list');
    $('t-sites').setAttribute('aria-selected', st.tab === 'sites');
    $('t-zones').setAttribute('aria-selected', st.tab === 'zones');
    if (st.tab === 'sites') {
      const top = [...shown].sort((a, b) => gapOf(b) - gapOf(a)).slice(0, 200);
      el.innerHTML = top.length ? top.map((s, k) =>
        `<button class="row${st.sel === s ? ' on' : ''}" data-i="${s.i}"><span class="n">${k + 1}</span>` +
        `<span class="a">${esc(s.addr || 'Block ' + s.block + ' lot ' + s.lot)}</span><span class="v">${fmt$(gapOf(s))}</span>` +
        `<span class="s">${pills(s)}${esc(s.zone)} · ${esc(s.hood)}</span></button>`).join('')
        : '<p style="padding:14px;color:var(--muted)">No lots match these filters.</p>';
    } else {
      const g = new Map();
      for (const s of shown) {
        const r = g.get(s.zone) || { zone: s.zone, redev: s.redev, n: 0, gap: 0, vac: 0 };
        r.n++; r.gap += gapOf(s); if (s.cat === 0) r.vac++; g.set(s.zone, r);
      }
      const rows = [...g.values()].sort((a, b) => b.gap - a.gap);
      const mx = rows.length ? rows[0].gap : 1;
      el.innerHTML = rows.map((r, k) =>
        `<button class="row" data-z="${esc(r.zone)}"><span class="n">${k + 1}</span>` +
        `<span class="a">${esc(r.zone)}</span><span class="v">${fmt$(r.gap)}</span>` +
        `<span class="s">${r.redev ? 'Redevelopment plan' : 'Base zone'} · ${fmtN(r.n)} sites, ${fmtN(r.vac)} vacant` +
        `<div class="bar" style="width:${Math.max(2, (100 * r.gap) / mx)}%"></div></span></button>`).join('');
    }
  }

  function detail() {
    const s = st.sel, el = $('detail');
    if (!s) { el.innerHTML = '<p class="empty">Select a lot on the map or in the list to see its numbers.</p>'; return; }
    const link = D.zone_links[s.zone];
    const capNow = st.his ? s.caph : s.cap;
    const fromPlan = !!s.basis;
    const empirical = !fromPlan && (s.redev || s.zone === 'WPD' || s.zone === 'H');
    el.innerHTML =
      `<div>${pills(s)}</div><h3>${esc(s.addr || 'No street address')}</h3>` +
      `<dl class="kv">` +
      (st.view === 'rz' ? `<dt>Rezoning upside</dt><dd><b>${fmt$(gapOf(s))}</b> a year</dd>` : '') +
      (st.view === 'rz' ? `<dt>If rezoned</dt><dd>${fmt$(s.rzp)} a year · ${esc(s.rzb)}</dd><dt>Transit</dt><dd>${fmtN(s.rzd)} m to ${esc(s.rzs)}</dd><dt>Current zoning</dt><dd>${fmt$(st.his ? s.poth : s.pot)} potential</dd>` : '') +
      `<dt>2026 bill</dt><dd>${fmt$(s.billed)}</dd>` +
      (st.view === 'rz' ? '' : `<dt>Potential</dt><dd>${fmt$(potOf(s))}${st.bon && s.bnote ? ' (with ' + esc(s.bnote) + ')' : ''}</dd>`) +
      `<dt>Height</dt><dd>${s.cat === 0 ? 'Vacant / parking' : (s.stories >= 0 ? s.stories + ' stories' : 'unknown')} now · ` +
        (s.far != null ? `plan allows floor-area ratio ${s.far}` : s.cap == null ? 'set by the plan\'s home limit' :
          empirical ? `plan's built height ~${s.cap} stories` : `${fromPlan ? 'plan' : 'zoning'} allows ${s.cap}`) +
        (st.his && s.hist && capNow !== s.cap ? `, historic cap ${capNow}` : '') + `</dd>` +
      `<dt>Lot</dt><dd>${fmtN(s.area)} sq ft · block ${esc(s.block)}, lot ${esc(s.lot)}</dd>` +
      `<dt>Zone</dt><dd>${link ? `<a href="${esc(link)}" target="_blank" rel="noopener">${esc(s.zone)}</a>` : esc(s.zone)}${s.redev ? ' (redevelopment plan)' : ''}${s.dist ? ' · ' + esc(s.dist) : ''}</dd>` +
      (s.hist ? `<dt>Historic</dt><dd>${esc(s.hist)}</dd>` : '') +
      `<dt>Area</dt><dd>${esc(s.hood)}${s.ward ? ' · ' + esc(wards[s.ward - 1].name) : ''}</dd>` +
      `<dt>Building</dt><dd class="mono">${esc(s.desc)}${s.yr ? ' · built ' + s.yr : ''}</dd>` +
      `<dt>Owner</dt><dd>${s.owner ? esc(s.owner) : 'Private owner (name not shown)'}</dd></dl>` +
      `<p style="margin:0;font-size:12px;color:var(--muted)">${s.basis ? esc(s.basis) + '.' + (s.noh ? ' This district does not allow housing; the gap is commercial floor area.' : '') : empirical
        ? 'Cap estimated from what comparable lots in this plan already pay per sq ft of land.'
        : 'Potential = lot area × allowed stories × neighborhood rate for new buildings.'}</p>`;
  }

  function select(s, zoom) {
    st.sel = s; detail(); list();
    if (s && zoom) {
      const bw = s.b[2] - s.b[0], bh = s.b[3] - s.b[1], c = Math.max(bw, bh, 120) * 3;
      const cx = (s.b[0] + s.b[2]) / 2, cy = (s.b[1] + s.b[3]) / 2;
      fit([cx - c, cy - c, cx + c, cy + c], 10);
    }
    draw();
  }

  function refresh() { filter(); if (st.sel && !shown.includes(st.sel)) st.sel = null; legend(); stats(); list(); detail(); draw(); }

  // ---- interaction
  const toWorld = (cx, cy) => [(cx - view.tx) / view.s, (cy - view.ty) / view.s];
  function pick(cx, cy) {
    const [wx, wy] = toWorld(cx, cy);
    for (let k = shown.length - 1; k >= 0; k--) {
      const s = shown[k], b = s.b;
      if (wx < b[0] || wx > b[2] || wy < b[1] || wy > b[3]) continue;
      if (hit.isPointInPath(s.path, wx, wy)) return s;
    }
    return null;
  }
  function zoomAt(f, cx, cy) {
    view.tx = cx - (cx - view.tx) * f; view.ty = cy - (cy - view.ty) * f; view.s *= f; draw();
  }
  cv.addEventListener('wheel', (e) => {
    e.preventDefault(); const r = cv.getBoundingClientRect();
    zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });

  const ptrs = new Map(); let moved = false, pinch0 = 0;
  cv.addEventListener('pointerdown', (e) => {
    cv.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, [e.clientX, e.clientY]); moved = false;
    if (ptrs.size === 2) { const [a, b] = [...ptrs.values()]; pinch0 = Math.hypot(a[0] - b[0], a[1] - b[1]); }
    cv.classList.add('drag');
  });
  cv.addEventListener('pointermove', (e) => {
    const r = cv.getBoundingClientRect();
    if (ptrs.has(e.pointerId)) {
      const p = ptrs.get(e.pointerId), dx = e.clientX - p[0], dy = e.clientY - p[1];
      if (ptrs.size === 2) {
        ptrs.set(e.pointerId, [e.clientX, e.clientY]);
        const [a, b] = [...ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (pinch0) zoomAt(d / pinch0, (a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top);
        pinch0 = d; moved = true; return;
      }
      if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
      view.tx += dx; view.ty += dy; ptrs.set(e.pointerId, [e.clientX, e.clientY]); draw();
      $('tip').hidden = true; return;
    }
    if (e.pointerType !== 'mouse') return;
    const s = pick(e.clientX - r.left, e.clientY - r.top), tip = $('tip');
    if (s) {
      tip.hidden = false; tip.style.left = e.clientX - r.left + 'px'; tip.style.top = e.clientY - r.top + 'px';
      tip.textContent = (s.addr || 'Block ' + s.block + ' lot ' + s.lot) + ' · ' + fmt$(gapOf(s)) + '/yr';
    } else tip.hidden = true;
  });
  const up = (e) => {
    const r = cv.getBoundingClientRect();
    if (!moved && ptrs.size === 1) select(pick(e.clientX - r.left, e.clientY - r.top), false);
    ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch0 = 0; cv.classList.remove('drag');
  };
  cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', (e) => { ptrs.delete(e.pointerId); cv.classList.remove('drag'); });
  cv.addEventListener('pointerleave', () => { $('tip').hidden = true; });
  $('zin').onclick = () => zoomAt(1.6, W / 2, H / 2);
  $('zout').onclick = () => zoomAt(1 / 1.6, W / 2, H / 2);
  $('zfit').onclick = () => { fit(world, 16); draw(); };

  $('list').addEventListener('click', (e) => {
    const b = e.target.closest('.row'); if (!b) return;
    if (b.dataset.i) select(sites[+b.dataset.i], true);
    else if (b.dataset.z) { st.zone = b.dataset.z; zsel.value = st.zone; st.tab = 'sites'; refresh(); zoomToShown(); }
  });
  function zoomToShown() {
    if (!shown.length) return;
    const b = [Infinity, Infinity, -Infinity, -Infinity];
    for (const s of shown) { b[0] = Math.min(b[0], s.b[0]); b[1] = Math.min(b[1], s.b[1]); b[2] = Math.max(b[2], s.b[2]); b[3] = Math.max(b[3], s.b[3]); }
    fit(b, 30); draw();
  }
  const tab = (t) => { st.tab = t; try { localStorage.setItem('jcbg-tab', t); } catch (e) {} list(); };
  $('t-sites').onclick = () => tab('sites'); $('t-zones').onclick = () => tab('zones');
  $('f-vac').onchange = (e) => { st.vac = e.target.checked; refresh(); };
  $('f-und').onchange = (e) => { st.und = e.target.checked; refresh(); };
  $('f-pub').onchange = (e) => { st.pub = e.target.checked; refresh(); };
  $('f-his').onchange = (e) => { st.his = e.target.checked; refresh(); };
  $('f-bon').onchange = (e) => { st.bon = e.target.checked; refresh(); };
  $('f-view').onchange = (e) => { st.view = e.target.value; document.body.dataset.view = st.view; refresh(); };
  $('f-metric').onchange = (e) => { st.metric = e.target.value; refresh(); };
  wsel.onchange = (e) => { st.ward = +e.target.value || 0; refresh(); if (st.ward) { fit(wards[st.ward - 1].b, 24); draw(); } else { fit(world, 16); draw(); } };
  $('f-wl').onchange = (e) => { st.wl = e.target.checked; legend(); draw(); };
  zsel.onchange = (e) => { st.zone = e.target.value; refresh(); if (st.zone) zoomToShown(); else { fit(world, 16); draw(); } };
  let qt = 0;
  $('f-q').oninput = (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value.trim().toLowerCase(); refresh(); }, 180); };

  new ResizeObserver(resize).observe(cv);
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', draw);
  new MutationObserver(draw).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  filter(); legend(); stats(); list(); detail(); resize();
})();
