/* Effigence shared frontend helpers. Loaded before per-screen scripts. */
(function () {
  const IC = {
    home:'<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
    energy:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>',
    carbon:'<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19.2 2.96c1 3.38 1.83 6.81.13 11.04C17 19.49 13 21 11 20z"/><path d="M2 21c0-3 1.85-5.36 5.08-6"/>',
    devices:'<path d="M3 21h18"/><path d="M5 21V7l7-4v18"/><path d="M19 21V11l-7-4"/><path d="M9 9v.01M9 12v.01M9 15v.01M9 18v.01"/>',
    assistant:'<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M8 10h.01M12 10h.01M16 10h.01"/>',
    rewards:'<circle cx="12" cy="8" r="6"/><path d="M8.5 13.5 7 22l5-3 5 3-1.5-8.5"/>',
    history:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h5"/>',
    settings:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 11-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 11-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 11-2.83-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 110-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 112.83-2.83l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 114 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 112.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 110 4h-.09a1.65 1.65 0 00-1.51 1z"/>',
    bell:'<path d="M18 8a6 6 0 00-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 01-3.4 0"/>',
    bolt:'<path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z"/>',
    moon:'<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
    sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    check:'<path d="M20 6L9 17l-5-5"/>',
    gauge:'<path d="M12 14l3-3"/><path d="M3.5 18a9 9 0 1 1 17 0"/>',
    alert:'<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/>',
    leaf:'<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19.2 2.96c1 3.38 1.83 6.81.13 11.04C17 19.49 13 21 11 20z"/><path d="M2 21c0-3 1.85-5.36 5.08-6"/>',
    tree:'<path d="M12 2 6 10h3l-4 6h5v6h4v-6h5l-4-6h3z"/>',
    car:'<path d="M5 13l1.5-4.5A2 2 0 0 1 8.4 7h7.2a2 2 0 0 1 1.9 1.5L19 13"/><path d="M4 13h16v4a1 1 0 0 1-1 1h-1a1 1 0 0 1-1-1v-1H7v1a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/><circle cx="7.5" cy="16" r="0"/>',
    plug:'<path d="M9 2v6M15 2v6M7 8h10v3a5 5 0 0 1-10 0z"/><path d="M12 16v4"/>',
    spark:'<path d="M12 3l1.6 4.6L18 9l-4.4 1.4L12 15l-1.6-4.6L6 9l4.4-1.4z"/>',
    tip:'<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12c.6.6 1 1.4 1 2h6c0-.6.4-1.4 1-2A7 7 0 0 0 12 2z"/>',
    search:'<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    filter:'<path d="M22 3H2l8 9.5V19l4 2v-8.5z"/>',
    spinner:'<path d="M12 2a10 10 0 1 0 10 10" opacity="1"/>'
  };
  function svg(name, size) {
    size = size || 16;
    return '<svg viewBox="0 0 24 24" width="' + size + '" height="' + size + '" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (IC[name] || '') + '</svg>';
  }
  function cssVar(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>]/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;' }[c])); }
  function hhmm(t) { return t && t.length >= 19 ? t.slice(11, 19) : ''; }
  function gradeFor(s) { return s>=90?'A':s>=80?'B':s>=70?'C':s>=58?'D':s>=45?'E':s>=30?'F':'G'; }
  function band(s) {
    if (s>=76) return { icon:'check', tone:'success', label:'On track' };
    if (s>=52) return { icon:'gauge', tone:'warning', label:'Review' };
    return { icon:'alert', tone:'danger', label:'High use' };
  }
  function toneStyle(tone){ return 'background:var(--'+tone+'-soft);color:var(--'+tone+')'; }
  function downsample(a,n){ if(!a||a.length<=n) return a||[]; const out=[],step=(a.length-1)/(n-1); for(let i=0;i<n;i++) out.push(a[Math.round(i*step)]); return out; }
  function pct(cur,base){ if(!base) return null; return Math.round((cur-base)/base*100); }
  function sparkline(data,color,w,h){
    w=w||200;h=h||28; if(!data||!data.length) return '';
    const min=Math.min.apply(null,data),max=Math.max.apply(null,data),rng=(max-min)||1,pad=2;
    const sx=(w-pad*2)/((data.length-1)||1);
    const pts=data.map((v,i)=>[pad+i*sx, pad+(1-(v-min)/rng)*(h-pad*2)]);
    const line=pts.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
    const area=line+' L'+pts[pts.length-1][0].toFixed(1)+','+h+' L'+pts[0][0].toFixed(1)+','+h+' Z';
    const id='sp'+Math.random().toString(36).slice(2,8);
    return '<svg width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'" style="display:block;max-width:100%" aria-hidden="true"><defs><linearGradient id="'+id+'" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="'+color+'" stop-opacity="0.28"/><stop offset="100%" stop-color="'+color+'" stop-opacity="0"/></linearGradient></defs><path d="'+area+'" fill="url(#'+id+')"/><path d="'+line+'" fill="none" stroke="'+color+'" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/><circle cx="'+pts[pts.length-1][0].toFixed(1)+'" cy="'+pts[pts.length-1][1].toFixed(1)+'" r="2.4" fill="'+color+'"/></svg>';
  }
  function baseChartOpts(){
    const grid=cssVar('--chart-grid'),fg3=cssVar('--fg-3');
    return {responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},
      plugins:{legend:{display:false},tooltip:{backgroundColor:cssVar('--bg-2'),titleColor:cssVar('--fg-1'),bodyColor:cssVar('--fg-2'),borderColor:cssVar('--border-1'),borderWidth:1,padding:10,cornerRadius:10,titleFont:{family:'Inter'},bodyFont:{family:'Inter'}}},
      scales:{x:{ticks:{color:fg3,font:{family:'Inter',size:10},maxTicksLimit:8},grid:{display:false},border:{display:false}},
              y:{beginAtZero:true,ticks:{color:fg3,font:{family:'Inter',size:10},maxTicksLimit:5},grid:{color:grid},border:{display:false}}}};
  }
  function setStatus(ok){
    const b=document.getElementById('statusBadge'); if(!b) return;
    if(ok){ b.style.cssText='background:var(--success-soft);color:var(--success)'; b.innerHTML='<span class="bdot"></span> All good'; }
    else{ b.style.cssText='background:var(--danger-soft);color:var(--danger)'; b.innerHTML='<span class="bdot"></span> Offline'; }
  }
  async function fetchJSON(u){
    try{ const r=await fetch(u); const j=await r.json(); setStatus(true); return j; }
    catch(e){ setStatus(false); throw e; }
  }

  function initTheme(){
    try{ const t=localStorage.getItem('ef-theme'); if(t) document.documentElement.setAttribute('data-theme',t); }catch(e){}
    const btn=document.getElementById('themeBtn');
    const sync=()=>{ if(btn) btn.innerHTML=svg(document.documentElement.getAttribute('data-theme')==='dark'?'sun':'moon',18); };
    if(btn){
      btn.addEventListener('click',()=>{
        const el=document.documentElement, dark=el.getAttribute('data-theme')==='dark';
        el.setAttribute('data-theme',dark?'light':'dark');
        try{ localStorage.setItem('ef-theme',dark?'light':'dark'); }catch(e){}
        sync(); if(window.EF_onTheme) window.EF_onTheme();
      });
    }
    sync();
    const bell=document.getElementById('bellBtn'); if(bell) bell.innerHTML=svg('bell',18);
    document.querySelectorAll('[data-icon]').forEach(el=>{ el.innerHTML=svg(el.getAttribute('data-icon'), +el.getAttribute('data-size')||16); });
  }
  document.addEventListener('DOMContentLoaded', initTheme);

  window.EF = { svg, cssVar, esc, hhmm, gradeFor, band, toneStyle, downsample, pct, sparkline, baseChartOpts, fetchJSON, IC };
})();

/* ---- v2 helpers: states, tick-up, modal, toast, onboarding ---- */
(function () {
  const EF = window.EF;
  Object.assign(EF.IC, {
    close:'<path d="M18 6 6 18M6 6l12 12"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
    edit:'<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    trash:'<path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m2 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>',
    gear:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>',
    heart:'<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z"/>',
    wifi:'<path d="M5 12.55a11 11 0 0 1 14 0M2 8.82a16 16 0 0 1 20 0M8.5 16.4a6 6 0 0 1 7 0M12 20h.01"/>',
    star:'<path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9 6.8 19.6l1-5.8L3.5 9.7l5.9-.9z"/>',
    hand:'<path d="M18 11V6a2 2 0 0 0-4 0v5M14 10V4a2 2 0 0 0-4 0v7M10 10.5V6a2 2 0 0 0-4 0v8a6 6 0 0 0 6 6h1a6 6 0 0 0 6-6v-3a2 2 0 0 0-4 0"/>'
  });

  EF.state = function (el, kind, opts) {
    opts = opts || {};
    const map = {
      loading: { ic: 'clock', t: opts.t || 'One moment…', p: opts.p || 'Pulling up your energy story…' },
      empty:   { ic: opts.icon || 'home', t: opts.t || 'Nothing here just yet',
                 p: opts.p || "We're just getting to know your home. Check back in a bit once your first readings come in." },
      error:   { ic: 'alert', t: opts.t || "Can't reach your home right now",
                 p: opts.p || "We couldn't load this. Make sure the brain is running, then it'll pick back up on its own." }
    };
    const m = map[kind] || map.empty;
    el.innerHTML = '<div class="ef-state"><span class="ic">' + EF.svg(m.ic, 22) + '</span><div class="t">' + EF.esc(m.t) + '</div><p>' + EF.esc(m.p) + '</p></div>';
  };

  EF.tickUp = function (el, to, opts) {
    opts = opts || {}; const dec = opts.dec || 0, prefix = opts.prefix || '', suffix = opts.suffix || '';
    if (!el) return;
    const from = parseFloat(el.getAttribute('data-v') || '0') || 0;
    if (Math.abs(from - to) < 0.005) { el.textContent = prefix + to.toFixed(dec) + suffix; el.setAttribute('data-v', to); return; }
    const dur = 600, t0 = performance.now();
    function step(t) {
      const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3), val = from + (to - from) * e;
      el.textContent = prefix + val.toFixed(dec) + suffix;
      if (k < 1) requestAnimationFrame(step); else { el.textContent = prefix + to.toFixed(dec) + suffix; el.setAttribute('data-v', to); }
    }
    requestAnimationFrame(step);
  };

  EF.toast = function (msg, icon) {
    let wrap = document.querySelector('.ef-toast-wrap');
    if (!wrap) { wrap = document.createElement('div'); wrap.className = 'ef-toast-wrap'; document.body.appendChild(wrap); }
    const t = document.createElement('div'); t.className = 'ef-toast';
    t.innerHTML = '<span class="ic">' + EF.svg(icon || 'check', 16) + '</span>' + EF.esc(msg);
    wrap.appendChild(t); requestAnimationFrame(() => t.classList.add('show'));
    setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 250); }, 2600);
  };

  /* Put a button into a spinner/disabled loading state (and back). */
  EF.btnLoading = function (btn, on) {
    if (!btn) return;
    if (on) {
      if (btn.dataset.loading === '1') return;
      btn.dataset.loading = '1';
      btn.dataset.label = btn.innerHTML;
      btn.classList.add('is-loading');
      btn.setAttribute('aria-busy', 'true');
      btn.disabled = true;
      btn.innerHTML = '<span class="ef-spin" aria-hidden="true"></span>';
    } else {
      if (btn.dataset.loading !== '1') return;
      btn.dataset.loading = '';
      btn.classList.remove('is-loading');
      btn.removeAttribute('aria-busy');
      btn.disabled = false;
      if (btn.dataset.label != null) btn.innerHTML = btn.dataset.label;
    }
  };

  EF.closeModal = function (bd) { if (!bd) return; bd.classList.remove('open'); setTimeout(() => bd.remove(), 220); };
  EF.modal = function (cfg) {
    const bd = document.createElement('div'); bd.className = 'ef-modal-backdrop';
    bd.innerHTML = '<div class="ef-modal" role="dialog" aria-modal="true" aria-label="' + EF.esc(cfg.title || '') + '">' +
      '<div class="ef-modal-head"><h3>' + EF.esc(cfg.title || '') + '</h3><button class="ef-iconbtn sm" data-close aria-label="Close">' + EF.svg('close', 18) + '</button></div>' +
      (cfg.steps ? '<div class="ef-steps">' + cfg.steps + '</div>' : '') +
      '<div class="ef-modal-body">' + (cfg.body || '') + '</div>' +
      (cfg.foot ? '<div class="ef-modal-foot">' + cfg.foot + '</div>' : '') + '</div>';
    document.body.appendChild(bd);
    const close = () => EF.closeModal(bd);
    bd.addEventListener('click', e => { if (e.target === bd) close(); });
    bd.querySelector('[data-close]').addEventListener('click', close);
    const onEsc = e => { if (e.key === 'Escape') { close(); document.removeEventListener('keydown', onEsc); } };
    document.addEventListener('keydown', onEsc);
    requestAnimationFrame(() => bd.classList.add('open'));
    if (cfg.onMount) cfg.onMount(bd, close);
    // focus the first field for keyboard users (skip the close button)
    setTimeout(() => {
      const f = bd.querySelector('.ef-modal-body input, .ef-modal-body select, .ef-modal-body textarea');
      if (f) { try { f.focus(); } catch (e) {} }
    }, 60);
    return { bd, close };
  };

  EF.maybeOnboard = function () {
    if (location.pathname !== '/' && location.pathname !== '/dashboard') return;
    try { if (localStorage.getItem('ef-onboarded')) return; } catch (e) { return; }
    const steps = [
      { ic: 'hand', t: 'Welcome to Effigence', p: "I'm your friendly energy companion. I keep an eye on where your electricity goes and quietly help you waste less of it — no spreadsheets, promise." },
      { ic: 'wifi', t: 'Your devices watch quietly', p: "Small switchboards around your home notice which appliances are on. You'll see it all here, in plain language — and I'll nudge you when something's worth changing." },
      { ic: 'heart', t: 'Give it a little time', p: "Your first readings land within a few minutes of everything running. Until then some cards will say they're still getting to know your home. That's normal!" }
    ];
    let i = 0;
    function dots() { return steps.map((_, k) => '<i class="' + (k <= i ? 'on' : '') + '"></i>').join(''); }
    function bodyHTML() {
      const s = steps[i];
      return '<div style="text-align:center;padding:8px 4px 0"><span style="width:64px;height:64px;border-radius:20px;background:var(--accent-soft);color:var(--accent);display:inline-grid;place-items:center;margin-bottom:14px">' +
        EF.svg(s.ic, 30) + '</span><h3 style="margin:0 0 8px;font:var(--heading-2)">' + EF.esc(s.t) + '</h3>' +
        '<p style="margin:0 auto;max-width:42ch;color:var(--fg-2)">' + EF.esc(s.p) + '</p></div>';
    }
    const m = EF.modal({
      title: '', steps: dots(), body: bodyHTML(),
      foot: '<button class="ef-btn ghost" data-skip>Skip</button><button class="ef-btn" data-next>Next</button>',
      onMount(bd, close) {
        function finish() { try { localStorage.setItem('ef-onboarded', '1'); } catch (e) {} close(); EF.toast("You're all set! 🌱", 'star'); }
        bd.querySelector('[data-skip]').addEventListener('click', finish);
        bd.querySelector('[data-next]').addEventListener('click', () => {
          if (i >= steps.length - 1) return finish();
          i++;
          bd.querySelector('.ef-modal-body').innerHTML = bodyHTML();
          bd.querySelector('.ef-steps').innerHTML = dots();
          if (i === steps.length - 1) bd.querySelector('[data-next]').textContent = "Let's go";
        });
      }
    });
  };
  document.addEventListener('DOMContentLoaded', () => { setTimeout(EF.maybeOnboard, 400); });
})();

/* ---- v4 helpers: extra icons + delta pill ---- */
(function () {
  const EF = window.EF;
  Object.assign(EF.IC, {
    wallet:'<path d="M21 12V7H5a2 2 0 0 1 0-4h14v4"/><path d="M3 5v14a2 2 0 0 0 2 2h16v-5"/><path d="M18 12a2 2 0 0 0 0 4h4v-4z"/>',
    'arrow-up':'<path d="M12 19V5M5 12l7-7 7 7"/>',
    'arrow-down':'<path d="M12 5v14M19 12l-7 7-7-7"/>'
  });
  /* pct: signed % change (null hides). goodWhenDown: true for cost/usage. */
  EF.deltaPill = function (pct, goodWhenDown) {
    if (pct == null || !isFinite(pct)) return '';
    if (Math.abs(pct) < 1) return '<span class="ef-delta flat">steady</span>';
    const up = pct > 0, good = goodWhenDown ? !up : up;
    return '<span class="ef-delta ' + (good ? 'good' : 'bad') + '">' +
      EF.svg(up ? 'arrow-up' : 'arrow-down', 11) + Math.abs(pct) + '%</span>';
  };
  /* label pill for eco band */
  EF.labelPill = function (label, tone) {
    return '<span class="ef-delta ' + (tone === 'success' ? 'good' : tone === 'danger' ? 'bad' : 'flat') + '">' + EF.esc(label) + '</span>';
  };
})();

/* ---- v4.1: dynamic chrome — live account block + working notifications ---- */
(function () {
  const EF = window.EF;
  async function hydrateChrome() {
    try {
      const [s, home] = await Promise.all([EF.fetchJSON('/api/settings'), EF.fetchJSON('/api/home')]);
      const n = document.getElementById('acctName'), sub = document.getElementById('acctSub');
      if (n) n.textContent = s.home_name || 'My home';
      if (sub) sub.innerHTML = '<span class="ef-dot"></span> live · ' + home.rooms.length + ' room' + (home.rooms.length === 1 ? '' : 's');
      const av = document.querySelector('.ef-avatar');
      if (av && s.home_name) av.textContent = s.home_name.trim().slice(0, 2).toUpperCase();
    } catch (e) {
      const sub = document.getElementById('acctSub'); if (sub) sub.textContent = 'offline';
    }
  }
  function bellSetup() {
    const bell = document.getElementById('bellBtn'); if (!bell) return;
    let tips = [];
    async function poll() {
      try {
        const feed = await EF.fetchJSON('/api/feed');
        tips = feed.filter(r => !String(r.message).startsWith('Nice')).slice(0, 8);
        const dot = document.getElementById('bellDot'); if (dot) dot.hidden = !tips.length;
      } catch (e) {}
    }
    bell.innerHTML = EF.svg('bell', 18) + '<span class="ef-bell-dot" id="bellDot" hidden></span>';
    bell.addEventListener('click', () => {
      const body = tips.length
        ? tips.map(r => '<div class="ef-notif"><span class="ef-ic" style="background:var(--warning-soft);color:var(--warning);width:28px;height:28px">' + EF.svg('tip', 14) + '</span>' +
            '<div><div class="t" style="text-transform:capitalize">' + EF.esc(r.label) + ' · ' + EF.hhmm(r.timestamp) + '</div>' +
            '<div class="s">' + EF.esc(r.message) + '</div></div></div>').join('')
        : '<div class="ef-state" style="padding:24px">' + EF.svg('check', 20) + '<div class="t">All caught up</div><p>No nudges right now.</p></div>';
      EF.modal({ title: 'Notifications', body, foot: '<button class="ef-btn ghost" data-close>Close</button>' });
    });
    poll(); setInterval(poll, 6000);
  }
  document.addEventListener('DOMContentLoaded', () => { hydrateChrome(); bellSetup(); setInterval(hydrateChrome, 15000); });
})();

/* ---- v5: comfort/RL icons + tag + comfort-state helpers ---- */
(function () {
  const EF = window.EF;
  Object.assign(EF.IC, {
    thermometer:'<path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/>',
    droplet:'<path d="M12 2.7 6.7 8a7.5 7.5 0 1 0 10.6 0z"/>',
    sun2:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    snow:'<path d="M12 2v20M4 6l16 12M20 6 4 18M2 12h20"/>',
    flame:'<path d="M12 2s5 4 5 9a5 5 0 0 1-10 0c0-2 1-3 1-3s0 2 2 2c1.5 0 1-3 1-4 0-2 0-3 1-5z"/>',
    cpu:'<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v2M15 2v2M9 20v2M15 20v2M2 9h2M2 15h2M20 9h2M20 15h2"/>',
    wind:'<path d="M3 8h10a2.5 2.5 0 1 0-2.5-2.5M3 12h15a2.5 2.5 0 1 1-2.5 2.5M3 16h8a2 2 0 1 1-2 2"/>',
    bulb:'<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12c.6.6 1 1.4 1 2h6c0-.6.4-1.4 1-2A7 7 0 0 0 12 2z"/>',
    user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    userx:'<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 12-5"/><path d="M17 8l4 4M21 8l-4 4"/>'
  });
  const TONE = { green:'t-green', blue:'t-blue', amber:'t-amber', violet:'t-violet', rose:'t-rose', gray:'t-gray' };
  EF.tag = function (label, tone, icon) {
    return '<span class="ef-tag ' + (TONE[tone] || 't-gray') + '">' +
      (icon ? EF.svg(icon, 12) : '') + EF.esc(label) + '</span>';
  };
  // room comfort state -> {label, tone, icon}
  EF.comfortState = function (state) {
    return ({
      cold:      { label: 'Cold',        tone: 'blue',  icon: 'snow' },
      warm:      { label: 'Warm',        tone: 'amber', icon: 'sun2' },
      comfortable:{ label: 'Comfortable', tone: 'green', icon: 'check' },
    })[state] || { label: 'No reading', tone: 'gray', icon: 'thermometer' };
  };
  const CAT_TAG = {
    heating:  { tone: 'amber',  icon: 'flame' },
    cooling:  { tone: 'blue',   icon: 'wind' },
    lighting: { tone: 'violet', icon: 'bulb' },
    neutral:  { tone: 'gray',   icon: 'plug' },
  };
  EF.catTag = function (category, label) {
    const c = CAT_TAG[category] || CAT_TAG.neutral;
    return EF.tag(label || category, c.tone, c.icon);
  };
  EF.confTag = function (conf) {
    return EF.tag((conf || 'new') + ' confidence', conf === 'high' ? 'green' : conf === 'medium' ? 'amber' : 'gray');
  };
})();
