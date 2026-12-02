// Progressive enhancement only: index.html is complete without JS (tools/site_render.py bakes every number).
(() => {
  'use strict';
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const IO = 'IntersectionObserver' in window;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const fmt = n => Math.round(n).toLocaleString('en-US');
  const once = (el, cb, opt = { threshold: 0.25 }) => {
    if (!IO) return cb(el);
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { io.unobserve(e.target); cb(e.target); } }), opt);
    io.observe(el);
  };
  const safe = f => { try { f(); } catch (e) { console.error(e); } };

  // count-ups: start from 0 on reveal, always end on the baked value
  safe(() => $$('.count[data-to]').forEach(el => {
    const to = +el.dataset.to, final = el.textContent;
    if (RM || !IO || !isFinite(to)) return;
    once(el, () => {
      const t0 = performance.now(), d = 1600;
      const step = t => { const p = Math.min(1, (t - t0) / d); el.textContent = p < 1 ? fmt(to * (1 - Math.pow(1 - p, 3))) : final; if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    });
  }));
  safe(() => !RM && $$('.glitch,.title').forEach(el => once(el, () => el.classList.add('go'))));

  // hero parallax
  safe(() => {
    const pws = $$('.drift .pw');
    if (RM || !pws.length) return;
    let tick = false;
    addEventListener('scroll', () => {
      if (tick || scrollY > innerHeight * 1.2) return; tick = true;
      requestAnimationFrame(() => { pws.forEach(w => { w.style.transform = `translate3d(0,${-scrollY * w.dataset.p}px,0)`; }); tick = false; });
    }, { passive: true });
  });

  // team cards: tap sprite = shiny, tap card = flip
  safe(() => $$('.card').forEach(c => c.addEventListener('click', e => {
    const s = e.target.closest('.spr');
    if (s && !c.classList.contains('flip')) { s.classList.toggle('shiny'); return; }
    c.classList.toggle('flip');
  })));

  // grow-on-reveal for baked bars/points (hidden with .pre only while waiting)
  const grow = el => { if (RM || !IO) return; el.classList.add('pre'); once(el, () => requestAnimationFrame(() => el.classList.remove('pre'))); };

  // glow-up: draw the baked line, pop the points
  safe(() => {
    const svg = $('#glowsvg'), path = svg && $('.ln', svg);
    if (!path || RM || !IO) return;
    const len = path.getTotalLength(), pts = $$('.pt', svg);
    path.style.strokeDasharray = len; path.style.strokeDashoffset = len;
    pts.forEach(p => { p.style.opacity = 0; p.style.transition = 'opacity .4s'; });
    once(svg, () => {
      path.style.transition = 'stroke-dashoffset 2.2s ease-out';
      requestAnimationFrame(() => { path.style.strokeDashoffset = 0; });
      pts.forEach((p, i) => setTimeout(() => { p.style.opacity = 1; }, 300 + i * 420));
    });
  });

  // scoreboard toggle
  safe(() => {
    const board = $('#board');
    if (!board) return;
    grow(board);
    $$('.toggle button').forEach(b => b.addEventListener('click', () => {
      $$('.toggle button').forEach(x => x.setAttribute('aria-selected', x === b));
      $$('.mode', board).forEach(m => { m.hidden = m.dataset.mode !== b.dataset.mode; });
      if (!RM) { board.classList.add('pre'); requestAnimationFrame(() => requestAnimationFrame(() => board.classList.remove('pre'))); }
    }));
  });
  safe(() => { const tl = $('#tl'); if (tl) grow(tl); });

  // heatmap tooltip
  safe(() => {
    const tip = $('#tip');
    $$('#heat .cell').forEach(c => c.addEventListener('click', () => {
      const on = c.getAttribute('aria-pressed') !== 'true';
      $$('#heat .cell').forEach(x => x.setAttribute('aria-pressed', 'false'));
      c.setAttribute('aria-pressed', on);
      tip.hidden = !on;
      const n = c.dataset.n;
      tip.innerHTML = `<img src="assets/sp/${c.dataset.s}.gif" alt="${n}" width="96" height="96"><div><b>${n} leads</b><br>We win ${c.dataset.v}% of these games${c.hasAttribute('data-min') ? ', her toughest lead.' : '.'}</div>`;
    }));
  });

  // reveal, nav, stepper
  safe(() => {
    $$('.reveal').forEach(el => once(el, e => e.classList.add('in'), { threshold: 0.12 }));
    if (!IO) return;
    const links = $$('.nav a');
    const nio = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) links.forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + e.target.id));
    }), { rootMargin: '-45% 0px -50% 0px' });
    $$('main section').forEach(s => nio.observe(s));
    $$('.stepper li').forEach(li => once(li, e => e.classList.add('on'), { rootMargin: '-35% 0px -35% 0px' }));
  });
  document.documentElement.classList.add('ready');
})();
