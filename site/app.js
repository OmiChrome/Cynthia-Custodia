(() => {
  'use strict';
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const get = (o, p) => p.split('.').reduce((a, k) => (a == null ? a : a[k]), o);
  const fmt = n => Math.round(n).toLocaleString('en-US');
  const h = (tag, attrs = {}, html = '') => { const e = document.createElement(tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (html) e.innerHTML = html; return e; };
  const sp = (s, shiny) => `assets/sp/${s}${shiny ? '-shiny' : ''}.gif`;
  const F = { pct0: v => Math.round(v) + '%', pct1: v => (+v).toFixed(1) + '%' };

  // run cb once when el is on screen
  const once = (el, cb, opt = { threshold: 0.25 }) => {
    if (!('IntersectionObserver' in window)) return cb(el);
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { io.unobserve(e.target); cb(e.target); } }), opt);
    io.observe(el);
  };
  const countUp = (el, to) => {
    if (RM) { el.textContent = fmt(to); return; }
    const t0 = performance.now(), d = 1600;
    const step = t => { const p = Math.min(1, (t - t0) / d), e = 1 - Math.pow(1 - p, 3); el.textContent = fmt(to * e); if (p < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  };

  const ROLES = {
    slaking: 'Tank lead. No Truant in this engine, so it attacks every turn.',
    marill: 'Priority Aqua Jet finisher.', garchomp: 'Main sweeper.', delibird: 'Ice Shard sniper.',
    gliscor: 'Second wall. Electric-immune.', azurill: '1-point cleaner.'
  };
  const SN = { hp: 'HP', attack: 'Atk', defense: 'Def', sp_atk: 'Sp.Atk', sp_def: 'Sp.Def', speed: 'Spe' };
  const title = s => s.replace(/-/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

  Promise.all(['data/stats.json', 'data/site.json'].map(u => fetch(u).then(r => r.json()))).then(([S, D]) => {
    const name = s => D.names[s] || title(s);

    // plain bindings
    $$('[data-k]').forEach(el => {
      const v = get(S, el.dataset.k);
      if (v == null) return;
      if (el.classList.contains('count')) { el.dataset.to = v; el.textContent = RM ? fmt(v) : '0'; once(el, () => countUp(el, v)); }
      else el.textContent = F[el.dataset.f] ? F[el.dataset.f](v) : (typeof v === 'number' ? fmt(v) : v);
    });
    $$('.glitch,.title').forEach(el => !RM && once(el, () => el.classList.add('go')));

    // Cynthia rows + hero drift
    $$('.row[data-cyn]').forEach(r => D.cynthia[r.dataset.cyn].forEach(s => r.append(h('img', { src: sp(s), alt: name(s), title: name(s), width: 80, height: 80, loading: 'lazy' }))));
    const drift = $('.drift');
    if (drift && !RM) {
      const pos = [[4, 10], [82, 6], [70, 62], [8, 70], [44, 82], [90, 40]];
      D.cynthia.public.forEach((s, i) => {
        const w = h('div', { class: 'pw', style: `position:absolute;left:${pos[i][0]}%;top:${pos[i][1]}%` });
        w.dataset.k = 0.15 + (i % 3) * 0.12;
        w.append(h('img', { src: sp(s), alt: '', style: `animation-delay:-${i * 1.4}s` }));
        drift.append(w);
      });
      let tick = false;
      const pws = $$('.pw', drift);
      addEventListener('scroll', () => {
        if (tick || scrollY > innerHeight * 1.2) return; tick = true;
        requestAnimationFrame(() => { pws.forEach(w => { w.style.transform = `translate3d(0,${-scrollY * w.dataset.k}px,0)`; }); tick = false; });
      }, { passive: true });
    }

    // team cards
    const cards = $('#cards');
    D.team.forEach((m, i) => {
      const stats = Object.entries(m.base).map(([k, v]) => `<div class="stat"><span>${SN[k] || k}</span><b>${v}</b><i style="transform:scaleX(${Math.min(1, v / 160)})"></i></div>`).join('');
      const c = h('button', { class: 'card reveal', 'aria-label': `${m.name}, tap to flip` }, `<div class="in3d">
        <div class="face front glass"><span class="slot">SLOT ${i + 1}${i === 0 ? ' · LEAD' : ''}</span><span class="cost">${m.cost}</span>
          <div class="spr"><img class="nm" src="${sp(m.species)}" alt="${m.name}" width="160" height="160" loading="lazy"><img class="sh" src="${sp(m.species, 1)}" alt="" width="160" height="160" loading="lazy"></div>
          <h3>${m.name}</h3><ol class="moves">${m.moves.map(x => `<li>${title(x)}</li>`).join('')}</ol><p class="role">${ROLES[m.species] || ''}</p></div>
        <div class="face back glass"><h3>${m.name}</h3><p class="sub">${m.types.map(title).join(' / ')} · BST ${m.bst} · cost ${m.cost}</p>${stats}</div></div>`);
      c.addEventListener('click', e => {
        const s = e.target.closest('.spr');
        if (s && !c.classList.contains('flip')) { s.classList.toggle('shiny'); return; }
        c.classList.toggle('flip');
      });
      cards.append(c);
    });

    // glow-up chart
    const pts = []; let best = -1;
    S.progress.forEach(p => { if (p.best_L > best + 0.05) { best = p.best_L; pts.push(p); } });
    const LBL = ['Best known team', 'CP-SAT start', 'Racing', 'Move order', 'Filler swap'];
    const MK = ['delibird', 'slaking', 'garchomp', 'gliscor', 'marill'];
    const svg = $('#glowsvg'), W = 800, H = 420, x0 = 60, x1 = 740, y0 = 330, y1 = 100, lo = 60, hi = 100;
    const X = i => x0 + (x1 - x0) * i / (pts.length - 1), Y = v => y0 - (y0 - y1) * (v - lo) / (hi - lo);
    let g = '';
    for (let v = lo; v <= hi; v += 10) g += `<line class="grid" x1="${x0}" x2="${x1}" y1="${Y(v)}" y2="${Y(v)}"/><text x="8" y="${Y(v) + 6}">${v}%</text>`;
    const d = pts.map((p, i) => `${i ? 'L' : 'M'}${X(i)},${Y(p.best_L)}`).join(' ');
    g += `<path class="ln" d="${d}"/>`;
    pts.forEach((p, i) => {
      const x = X(i), y = Y(p.best_L), up = i ? 1 : -1, ta = i === 0 ? 'start' : i === pts.length - 1 ? 'end' : 'middle';
      g += `<g class="pt"><circle cx="${x}" cy="${y}" r="9" fill="#F08FA8" stroke="#1A1416" stroke-width="3"/>
        <image class="mk" href="${sp(MK[i] || 'slaking')}" x="${x - 32}" y="${y - 74}" width="64" height="64"/>
        <text class="lab" x="${x}" y="${y + (up > 0 ? 44 : -84)}" text-anchor="${ta}">${(+p.best_L).toFixed(1)}%</text>
        <text x="${x}" y="${y + (up > 0 ? 66 : -120)}" text-anchor="${ta}">${LBL[i] || ''}</text></g>`;
    });
    g += `<text x="${x0}" y="${H - 14}">${fmt(pts[0].battles)} battles</text><text x="${x1}" y="${H - 14}" text-anchor="end">${fmt(pts[pts.length - 1].battles)} battles</text>`;
    svg.innerHTML = g;
    const path = $('.ln', svg), len = path.getTotalLength();
    if (!RM) { path.style.strokeDasharray = len; path.style.strokeDashoffset = len; }
    once(svg, () => {
      if (!RM) { path.style.transition = 'stroke-dashoffset 2.2s ease-out'; requestAnimationFrame(() => { path.style.strokeDashoffset = 0; }); }
      $$('.pt', svg).forEach((p, i) => setTimeout(() => p.classList.add('on'), RM ? 0 : 300 + i * 420));
    });

    // scoreboard
    const F1 = S.final.scores, B = S.baselines.teams, PR = S.policy.holdout.results;
    const MODES = {
      team: {
        groups: [['public', 'Public'], ['aggressive', 'Aggressive'], ['patient', 'Patient'], ['mean', 'Official score']],
        rows: [{ n: 'Ours', us: 1, v: { ...F1, mean: F1.L } }, ...B.map(b => ({ n: b.name.split('/').pop().replace(/\s*\(.*/, '').replace('.json', ''), v: b }))],
        note: `Ours: ${fmt(S.final.holdout.n_per_variant_tier1)} battles per variant on fresh seeds, original simulator. Others: ${S.baselines.N} battles per variant.`
      },
      policy: {
        groups: [['giratina', 'Giratina mode'], ['aggressive', 'Aggressive'], ['patient', 'Patient'], ['P', 'Policy score P']],
        rows: [['e96a49 no policy', 'Our team, no policy'], ['e96a49+datasage policy', '+ DataSage policy'], ['e96a49+meomeow policy', '+ MEOMEOW policy'], ['e96a49+policy', '+ our policy'], ['a46047+policy', 'Policy team + our policy', 1]]
          .filter(r => PR[r[0]]).map(([k, n, us]) => ({ n, us, v: Object.fromEntries(Object.entries(PR[k]).map(([a, b]) => [a, b * 100])) })),
        note: 'Passing a policy swaps public Cynthia for her Giratina team, so this is a different score (P), not the official one.'
      }
    };
    const board = $('#board');
    const draw = mode => {
      const M = MODES[mode];
      board.innerHTML = M.groups.map(([k, t]) => `<div class="grp"><h4>${t}</h4>${M.rows.map(r => `<div class="bar${r.us ? ' us' : ''}"><span>${r.n}</span><span class="tr"><i data-w="${(r.v[k] || 0) / 100}"></i></span><b>${(+(r.v[k] || 0)).toFixed(1)}%</b></div>`).join('')}</div>`).join('');
      $('#boardnote').textContent = M.note;
      const grow = () => requestAnimationFrame(() => $$('i[data-w]', board).forEach(i => { i.style.transform = `scaleX(${i.dataset.w})`; }));
      board.dataset.seen ? grow() : once(board, () => { board.dataset.seen = 1; grow(); });
    };
    $$('.toggle button').forEach(b => b.addEventListener('click', () => {
      $$('.toggle button').forEach(x => x.setAttribute('aria-selected', x === b));
      draw(b.dataset.mode);
    }));
    draw('team');

    // funnel
    const C = S.combinatorics, lg = s => { const m = /([\d.]+) x 10\^(\d+)/.exec(s); return m ? Math.log10(+m[1]) + +m[2] : Math.log10(+s || 1); };
    const layers = [[C.full_team_space.team_space.sci, 'every legal team'], [C.pruned.team_space.sci, 'after pruning to strong sets'], [fmt(C.checked.unique_teams_total), 'teams actually simulated'], ['1', 'winner']];
    const top = lg(layers[0][0]);
    $('#funnel').innerHTML = layers.map(([v, t]) => `<div class="glass layer reveal" style="width:${Math.max(34, 100 * lg(v.replace(/,/g, '')) / top)}%"><b>${v.replace(' x ', '×')}</b><span>${t}</span></div>`).join('');

    // exploits
    const E = S.facts.exploits, ra = a => `−${a[0]}–${a[1]} pp`;
    const EX = [
      ['🦥', ra(E.pillar_loss_pp), 'Slaking has no Truant here', '670 BST for 13 points, and it attacks every turn. Losing a pillar costs this much.'],
      ['🧊', `${E.fire_punch_first_public_pp} pp`, 'Move order is part of the team', 'The AI cannot see HP and ties go to the first slot. Fire Punch first instead of Ice Punch costs this on public.'],
      ['🍼', `+${(F1.public - E.public_before_fillers).toFixed(1)} pp`, '1–4 point babies decide public', 'Aqua Jet, Ice Shard and Blizzard finish her weakened Garchomp.'],
      ['🎯', ra(E.scout_loss_pp), 'Scout leads backfire', 'Leading with a cheap sacrifice loses this much.'],
      ['🪤', `${E.competitor_claim_pct}%`, 'Those claims used the wrong Cynthia', 'Passing a policy swaps public Cynthia for Giratina mode, so the numbers are not comparable.']
    ];
    $('#snap').innerHTML = EX.map(([e, n, t, p]) => `<article class="glass ex"><div class="em" aria-hidden="true">${e}</div><b>${n}</b><h3>${t}</h3><p>${p}</p></article>`).join('');

    // heatmap
    const L = S.per_lead_public, vals = Object.values(L), mn = Math.min(...vals), mx = Math.max(...vals);
    const mix = t => { const a = [181, 106, 128], b = [246, 193, 206]; return `rgb(${a.map((c, i) => Math.round(c + (b[i] - c) * t)).join(',')})`; };
    const heat = $('#heat'), tip = $('#tip');
    Object.entries(L).forEach(([s, v]) => {
      const c = h('button', { class: 'cell', 'aria-pressed': 'false', style: `background:${mix((v - mn) / ((mx - mn) || 1))}` }, `${(+v).toFixed(1)}%<small>${name(s)}</small>`);
      c.addEventListener('click', () => {
        const on = c.getAttribute('aria-pressed') !== 'true';
        $$('.cell', heat).forEach(x => x.setAttribute('aria-pressed', 'false'));
        c.setAttribute('aria-pressed', on);
        tip.hidden = !on;
        tip.innerHTML = `<img src="${sp(s)}" alt="${name(s)}" width="96" height="96"><div><b>${name(s)} leads</b><br>We win ${(+v).toFixed(1)}% of these games${v === mn ? ' — her toughest lead.' : '.'}</div>`;
      });
      heat.append(c);
    });

    // luck vs skill
    const LS = S.luck_split, parts = [[F1.public, 'wins', '#F6C1CE'], [LS.luck_pp, 'lost to luck', '#D8B46A'], [LS.struct_pp, 'lost to the matchup', '#B56A80']];
    const tot = parts.reduce((a, p) => a + p[0], 0), ceil = 100 * (F1.public + LS.luck_pp) / tot;
    const luck = $('#luck');
    luck.innerHTML = parts.map(([v, t, c]) => `<i style="width:${100 * v / tot}%;background:${c}" title="${t}">${v >= 5 ? (+v).toFixed(1) : ''}</i>`).join('') + `<div class="ceil" style="left:${ceil}%"><span>luck-free ceiling ${(F1.public + LS.luck_pp).toFixed(1)}%</span></div>`;
    luck.insertAdjacentHTML('afterend', `<div class="key">${parts.map(([v, t, c]) => `<span><i style="background:${c}"></i>${t} ${(+v).toFixed(1)}</span>`).join('')}</div>`);
    $('#lucknote').textContent = `Crits and misses explain most public losses. With no bad luck the official score could reach ${LS.ceiling_L}%.`;

    // timeline
    const st = S.sessions.by_stage;
    const TL = [['S1', S.sessions.S1_reconstructed_battles], ['S2', st.S2.sqlite_battles], ['S3', st.S3.sqlite_battles], ['S4', st.S4.sqlite_battles], ['S5', st.S5.sqlite_battles], ['S6', S.sessions.actions_by_name_prefix.S6.battles_run]];
    const tmax = Math.max(...TL.map(t => t[1]));
    const tl = $('#tl');
    tl.innerHTML = TL.map(([k, v]) => `<div class="tlr"><span class="lbl">${k}<small>${(st[k] && st[k].label || k).replace(/^S\d\s*/, '').replace(/[()]/g, '')}</small></span><span class="tr"><i data-w="${Math.max(0.02, v / tmax)}"></i><b>${v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : fmt(v)}</b></span></div>`).join('');
    once(tl, () => $$('i[data-w]', tl).forEach(i => { i.style.transform = `scaleX(${i.dataset.w})`; }));

    observe();
  }).catch(err => { console.error(err); observe(); });

  // reveal, nav, stepper
  function observe() {
    $$('.reveal').forEach(el => once(el, e => e.classList.add('in'), { threshold: 0.12 }));
    if (!('IntersectionObserver' in window)) return;
    const links = $$('.nav a');
    const nio = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) links.forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + e.target.id));
    }), { rootMargin: '-45% 0px -50% 0px' });
    $$('main section').forEach(s => nio.observe(s));
    $$('.stepper li').forEach(li => once(li, e => e.classList.add('on'), { rootMargin: '-35% 0px -35% 0px' }));
  }
})();
