'use strict';
const $app = document.getElementById('app');
const GRADE = {10: "י'", 11: 'י"א', 12: 'י"ב'};
const STATUS = {pending: ['מתוכנן', ''], selected: ['מתוכנן', ''], in_progress: ['בהפקה', 'wip'], ready: ['מוכן, לפני פרסום', 'wip'], published: ['פורסם', 'pub'], blocked: ['בהמתנה', '']};
const cache = {};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const safeUrl = u => /^https:\/\//.test(u || '') ? u : '';

async function load(subject) {
  if (!cache[subject]) {
    const r = await fetch(`data/${encodeURIComponent(subject)}.json`);
    if (!r.ok) throw new Error('data');
    cache[subject] = await r.json();
  }
  return cache[subject];
}
function route() {
  const [path, qs] = (location.hash.slice(1) || '/').split('?');
  return {parts: path.split('/').filter(Boolean), q: new URLSearchParams(qs || '')};
}
function qsOf(sel) { return sel ? `?p=${encodeURIComponent(sel)}` : ''; }
function inPl(ch, sel) { return !sel || ch.playlists.includes(sel); }
function statusBadge(ch) {
  const [t, cls] = STATUS[ch.status] || STATUS.pending;
  return `<span class="badge ${cls}">${t}</span>`;
}
function levelsText(ch) {
  return Object.keys(ch.levels).sort().map(l => `${l} יח"ל (כיתה ${ch.levels[l].map(g => GRADE[g]).join(', ')})`).join(' · ');
}
function playlistChooser(d, sel) {
  const rows = [3, 4, 5].map(l => {
    const pills = d.playlists.filter(p => p.level === l).map(p =>
      `<button class="pill" data-p="${p.id}" aria-pressed="${p.id === sel}">כיתה ${GRADE[p.grade]}</button>`).join('');
    return `<div class="lvrow"><b>${l} יח"ל</b>${pills}</div>`;
  }).join('');
  return `<div role="group" aria-label="בחירת רמה וכיתה">${rows}<div class="lvrow"><button class="pill" data-p="" aria-pressed="${!sel}">הצג הכול</button></div></div>`;
}

async function home(q) {
  const d = await load('math');
  const sel = q.get('p') || '';
  const pl = d.playlists.find(p => p.id === sel);
  const cards = d.units.map(u => {
    const chs = u.chapters.map(c => d.chapters[c]).filter(c => c.type === 'lesson');
    const n = chs.filter(c => inPl(c, sel)).length;
    const dim = sel && n === 0;
    return `<a class="card${dim ? ' dim' : ''}" href="#/math/u${String(u.number).padStart(2, '0')}${qsOf(sel)}" style="background:${esc(u.bg)}">
      <span class="bar" style="background:${esc(u.accent)}"></span>
      <span class="n">יחידה ${u.number} · ${esc(u.family_name)}</span><span class="t">${esc(u.name)}</span>
      <span class="m">${sel ? `${n} פרקים ב${esc(pl.title)}` : `${chs.length} פרקים`}</span></a>`;
  }).join('');
  $app.innerHTML = `<h1>מתמטיקה</h1>
    <p class="muted">בחרו רמה וכיתה כדי לראות רק את הפרקים שלכם. כל פרק הוא סרטון קצר אחד. תוכנית ${esc(d.subject.exam_year)}.</p>
    ${playlistChooser(d, sel)}${pl && safeUrl(pl.youtube) ? `<p><a href="${esc(pl.youtube)}" target="_blank" rel="noopener">לרשימת ההשמעה ביוטיוב: ${esc(pl.title)}</a></p>` : ''}<div class="wall">${cards}</div>`;
  $app.querySelectorAll('[data-p]').forEach(b => b.onclick = () => { location.hash = '#/' + qsOf(b.dataset.p); });
}

async function unit(un, q) {
  const d = await load('math');
  const sel = q.get('p') || '';
  const u = d.units.find(x => `u${String(x.number).padStart(2, '0')}` === un);
  if (!u) return notFound();
  const rows = u.chapters.map(c => d.chapters[c]).map(c => {
    const off = !inPl(c, sel);
    const label = c.type === 'intro' ? 'פתיח' : c.type === 'summary' ? 'סיכום' : c.id;
    return `<li><a class="row${off ? ' off' : ''}" href="#/v/math/${c.code}${qsOf(sel)}">
      <span class="code">${esc(label)}</span><span class="ttl">${esc(c.title)}</span>
      ${c.priority === 'low' ? '<span class="badge">יורד בתשפ"ז</span>' : ''}${statusBadge(c)}</a></li>`;
  }).join('');
  $app.innerHTML = `<div class="crumbs"><a href="#/${qsOf(sel)}">מתמטיקה</a> › יחידה ${u.number}</div>
    <h1 style="border-inline-start:8px solid ${esc(u.accent)};padding-inline-start:10px">${esc(u.name)}</h1>
    <p class="muted">${esc(u.goal)}</p>${playlistChooser(d, sel)}<ul class="list" style="margin-top:12px">${rows}</ul>`;
  $app.querySelectorAll('[data-p]').forEach(b => b.onclick = () => { location.hash = `#/math/${un}${qsOf(b.dataset.p)}`; });
}

async function chapter(subject, code, q) {
  const d = await load(subject);
  const sel = q.get('p') || '';
  const c = d.chapters[code];
  if (!c) return notFound();
  const u = d.units.find(x => x.number === c.unit);
  const seq = u.chapters.filter(k => inPl(d.chapters[k], sel));
  const i = seq.indexOf(code);
  const prev = i > 0 ? d.chapters[seq[i - 1]] : null, next = i >= 0 && i < seq.length - 1 ? d.chapters[seq[i + 1]] : null;
  const yt = safeUrl(c.youtube && (c.youtube.url || c.youtube));
  const tt = safeUrl(c.tiktok && c.tiktok.url);
  const plNames = c.playlists.map(id => d.playlists.find(p => p.id === id)?.title).filter(Boolean);
  const unitHref = `#/math/u${String(u.number).padStart(2, '0')}${qsOf(sel)}`;
  $app.innerHTML = `<div class="crumbs"><a href="#/${qsOf(sel)}">מתמטיקה</a> › <a href="${unitHref}">יחידה ${u.number}: ${esc(u.name)}</a></div>
    <h1>${esc(c.title)}</h1>
    <p class="muted">${esc(c.id)} · ${statusBadge(c)}</p>
    <div class="hero">${yt ? `<a class="btn" href="${esc(yt)}">צפייה בסרטון</a>` : '<span class="note">הסרטון הזה עדיין בהכנה.</span>'}
      ${tt ? `<a class="btn ghost" href="${esc(tt)}" target="_blank" rel="noopener">הסרטון בטיקטוק</a>` : ''}
      <button class="btn ghost" id="cp">העתקת קישור לפרק</button></div>
    <p><b>רמות וכיתות:</b> ${esc(levelsText(c))}</p>
    ${plNames.length ? `<p class="muted">נכלל ברשימות: ${plNames.map(esc).join(' · ')}</p>` : ''}
    ${c.mikud ? `<div class="note"><b>הערת מיקוד:</b> ${esc(c.mikud)}</div>` : ''}
    ${c.has_script ? `<h2>התסריט</h2><div class="script">${esc(c.script)}</div>` : ''}
    <div class="pn">${prev ? `<a href="#/v/${subject}/${prev.code}${qsOf(sel)}">→ ${esc(prev.title)}</a>` : '<span></span>'}
      ${next ? `<a href="#/v/${subject}/${next.code}${qsOf(sel)}">${esc(next.title)} ←</a>` : '<span></span>'}</div>`;
  document.title = `${c.title} · בגרות בדקה`;
  document.getElementById('cp').onclick = async e => {
    const url = `${location.origin}${location.pathname}#/v/${subject}/${code}`;
    try { await navigator.clipboard.writeText(url); e.target.textContent = 'הקישור הועתק'; } catch { e.target.textContent = url; }
  };
}
function notFound() { $app.innerHTML = '<h1>לא נמצא</h1><p><a href="#/">חזרה למפת הקורס</a></p>'; }

async function render() {
  document.title = 'בגרות בדקה · מפת הקורס';
  const {parts, q} = route();
  try {
    if (!parts.length) await home(q);
    else if (parts[0] === 'v' && parts.length === 3) await chapter(parts[1], parts[2], q);
    else if (parts[0] === 'math' && parts[1]) await unit(parts[1], q);
    else notFound();
  } catch (e) { $app.innerHTML = '<p>לא הצלחנו לטעון את הנתונים. נסו לרענן.</p>'; }
  window.scrollTo(0, 0);
}
addEventListener('hashchange', render);
render();
