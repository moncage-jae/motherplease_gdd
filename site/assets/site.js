// 마더 플리즈 기획서 공통 동작: 문서 탭, 목차, 검색, 밝기, 다이어그램
(function () {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const root = document.body.dataset.root || '';
  const isDark = () => {
    const t = document.documentElement.dataset.theme;
    return t ? t === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  };

  const nav = $('.docs-nav');
  // 좁은 화면에서는 지금 문서의 이름이 보이도록 위쪽 메뉴를 옮긴다
  const markNav = (link) => {
    $$('[aria-current]', nav).forEach((a) => a.removeAttribute('aria-current'));
    link.setAttribute('aria-current', 'page');
    nav.scrollLeft = link.offsetLeft - nav.offsetLeft - 8;
  };
  if ($('[aria-current]', nav)) markNav($('[aria-current]', nav));

  // 1) 목차: h2 아래에 h3를 접어 두고, 지금 읽는 장만 펼친다. 탭으로 나뉜 문서는 저마다 목차를 갖는다
  const toc = $('#toc');
  const docs = $$('article.doc');
  let spy = () => {};
  if (toc) {
    const build = (box) => {
      const top = document.createElement('ul');
      const links = new Map();
      let sub = null;
      $$('h2[id], h3[id]', box).forEach((h) => {
        const li = document.createElement('li');
        const a = document.createElement('a');
        a.href = '#' + h.id;
        a.textContent = h.textContent.trim();
        li.append(a);
        if (h.tagName === 'H2') { sub = null; top.append(li); }
        else {
          if (!sub) { sub = document.createElement('ul'); (top.lastElementChild || top).append(sub); }
          sub.append(li);
        }
        links.set(h, a);
        const mark = document.createElement('a');
        mark.className = 'anchor'; mark.href = '#' + h.id; mark.textContent = '#';
        mark.setAttribute('aria-label', '이 항목의 주소');
        h.append(mark);
      });
      return { top, links, heads: [...links.keys()] };
    };
    const lists = new Map((docs.length ? docs : [$('main')]).map((box) => [box, build(box)]));
    let list = null, current = null;

    spy = () => {
      let now = list.heads[0];
      for (const h of list.heads) { if (h.getBoundingClientRect().top < 130) now = h; else break; }
      if (now === current || !now) return;
      current = now;
      $$('[aria-current]', toc).forEach((a) => a.removeAttribute('aria-current'));
      $$('li.open', toc).forEach((li) => li.classList.remove('open'));
      const a = list.links.get(now);
      a.setAttribute('aria-current', 'true');
      let li = a.parentElement;
      while (li && li !== toc) { if (li.tagName === 'LI') li.classList.add('open'); li = li.parentElement; }
      const box = toc.getBoundingClientRect(), r = a.getBoundingClientRect();
      if (r.top < box.top + 20 || r.bottom > box.bottom - 20) toc.scrollTop += r.top - box.top - box.height / 3;
    };
    const useList = (box) => { list = lists.get(box); current = null; toc.replaceChildren(list.top); };
    useList(docs[0] || $('main'));

    let queued = false;
    addEventListener('scroll', () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; spy(); });
    }, { passive: true });

    // 탭: 주소의 # 뒤에 적힌 문서나 절이 들어 있는 문서 하나만 보여 준다
    if (docs.length) {
      const siteTitle = document.title;
      let shown = null;
      const route = () => {
        const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
        const doc = (target && target.closest('article.doc')) || shown || docs[0];
        if (doc !== shown) {
          shown = doc;
          docs.forEach((d) => { d.hidden = d !== doc; });
          markNav($(`a[href="gdd.html#${doc.id}"]`, nav));
          document.title = `${doc.dataset.title} · ${siteTitle}`;
          useList(doc);
          draw();
        }
        if (target && target !== doc) target.scrollIntoView(); else scrollTo(0, 0);
        spy();
      };
      addEventListener('hashchange', route);
      // 같은 주소를 다시 누르면 hashchange가 일어나지 않으므로 직접 옮긴다
      document.addEventListener('click', (e) => {
        const a = e.target.closest('a[href*="#"]');
        if (a && a.href === location.href) route();
      });
      addEventListener('DOMContentLoaded', route);
    } else spy();

    const btn = $('.menu-btn');
    const setOpen = (on) => { document.body.classList.toggle('toc-open', on); btn.setAttribute('aria-expanded', on); };
    btn.addEventListener('click', () => setOpen(!document.body.classList.contains('toc-open')));
    toc.addEventListener('click', (e) => { if (e.target.closest('a')) setOpen(false); });
    $('main').addEventListener('click', () => setOpen(false));
    addEventListener('keydown', (e) => { if (e.key === 'Escape') setOpen(false); });
  }

  // 2) 다이어그램: 숨은 탭의 것은 크기를 잴 수 없으므로, 탭이 보일 때 그린다
  const diagrams = $$('.mermaid');
  diagrams.forEach((d) => { d.dataset.src = d.textContent; });
  function draw(again) {
    if (!window.mermaid) return;
    if (again) diagrams.forEach((d) => { d.removeAttribute('data-processed'); d.textContent = d.dataset.src; });
    const nodes = diagrams.filter((d) => !d.dataset.processed && !d.closest('[hidden]'));
    if (!nodes.length) return;
    window.mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: isDark() ? 'dark' : 'neutral', fontFamily: 'inherit' });
    window.mermaid.run({ nodes }).then(() => {
      // 좁은 화면에서 글자가 너무 작아지지 않게 하고, 넘치면 옆으로 밀어 본다
      nodes.forEach((d) => { const svg = $('svg', d); if (svg) svg.style.minWidth = Math.min(parseFloat(svg.style.maxWidth) || 640, 640) + 'px'; });
    }).catch((e) => console.error('다이어그램 오류', e));
  }

  // 3) 밝기
  $('.theme-btn').addEventListener('click', () => {
    const next = isDark() ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('gdd-theme', next); } catch (e) { /* 저장 못 해도 이번 화면에는 적용된다 */ }
    draw(true);
    dispatchEvent(new Event('gdd-theme'));
  });

  // 4) 전체 문서 검색
  const dlg = document.createElement('dialog');
  dlg.className = 'search';
  dlg.setAttribute('aria-label', '전체 문서 검색');
  const input = document.createElement('input');
  input.type = 'search'; input.placeholder = '모든 문서에서 찾기'; input.setAttribute('aria-label', '검색어');
  const list = document.createElement('ol');
  dlg.append(input, list);
  document.body.append(dlg);

  function highlight(el, text, words) {
    const re = new RegExp('(' + words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'ig');
    text.split(re).forEach((part, i) => {
      if (i % 2) { const m = document.createElement('mark'); m.textContent = part; el.append(m); } else el.append(part);
    });
  }
  // 검색창(input)과 결과 목록(list)을 잇는다. 위쪽 검색 창과 첫 화면 검색창이 함께 쓴다.
  function finder(input, list) {
    let selected = 0;
    function select(i) {
      const items = $$('a', list);
      if (!items.length) return;
      selected = (i + items.length) % items.length;
      items.forEach((a, k) => a.setAttribute('aria-selected', k === selected));
      items[selected].scrollIntoView({ block: 'nearest' });
    }
    function search() {
      const words = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      list.textContent = '';
      if (!words.length) return;
      const hits = [];
      for (const e of window.GDD_INDEX || []) {
        const title = e.h.toLowerCase(), body = e.t.toLowerCase();
        if (!words.every((w) => title.includes(w) || body.includes(w))) continue;
        let score = 0;
        words.forEach((w) => { if (title.includes(w)) score += 20; score += Math.min(body.split(w).length - 1, 8); });
        if (e.u.endsWith('-changes')) score -= 15;
        hits.push([score, e]);
      }
      hits.sort((a, b) => b[0] - a[0]);
      if (!hits.length) {
        const li = document.createElement('li'); li.className = 'empty'; li.textContent = '찾은 내용이 없습니다. 낱말을 줄여 보세요.'; list.append(li); return;
      }
      hits.slice(0, 30).forEach(([, e]) => {
        const li = document.createElement('li'), a = document.createElement('a'), b = document.createElement('b'), s = document.createElement('small');
        a.href = root + e.u;
        highlight(b, e.h, words);
        const at = Math.max(0, e.t.toLowerCase().indexOf(words[0]) - 40);
        s.append(e.d + ' · ');
        highlight(s, (at ? '…' : '') + e.t.slice(at, at + 150), words);
        a.append(b, s); li.append(a); list.append(li);
      });
      select(0);
    }
    input.addEventListener('input', search);
    input.parentElement.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { e.preventDefault(); select(selected + 1); }
      if (e.key === 'ArrowUp') { e.preventDefault(); select(selected - 1); }
      if (e.key === 'Enter' && e.target === input && !e.isComposing) { const a = $$('a', list)[selected]; if (a) a.click(); }
    });
  }
  finder(input, list);
  const homeInput = $('.home-search input');
  if (homeInput) finder(homeInput, $('.home-search ol'));
  const open = () => { if (!dlg.open) { dlg.showModal(); input.select(); } };
  $('.search-btn').addEventListener('click', open);
  dlg.addEventListener('click', (e) => { if (e.target === dlg || e.target.closest('a')) dlg.close(); });
  addEventListener('keydown', (e) => {
    if (e.target.matches('input, textarea, select')) return;
    if (e.key === '/' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k')) { e.preventDefault(); if (homeInput) homeInput.focus(); else open(); }
  });

  // 5) 에셋 리스트: 모두 펼치기, 접기, 만들어야 할 것만 보기
  const dirs = $$('.asset-dir');
  const openTarget = () => { const d = dirs.find((x) => x.id === location.hash.slice(1)); if (d) { d.open = true; d.scrollIntoView(); } };
  openTarget();
  addEventListener('hashchange', openTarget);
  $$('[data-assets]').forEach((b) => b.addEventListener('click', () => {
    const act = b.dataset.assets;
    if (act !== 'missing') { dirs.forEach((d) => { d.open = act === 'open'; }); return; }
    const on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', on);
    dirs.forEach((d) => {
      const rows = $$('tbody tr', d);
      rows.forEach((r) => { r.hidden = on && !r.matches('.none, .sub'); });
      d.hidden = on && rows.every((r) => r.hidden);
      d.open = on && !d.hidden;
    });
  }));
})();
