// ── State ──────────────────────────────────────────────────────────────────
let isAdmin = false;
const items = { upcoming: [], past: [], team: [] };
const editing = { upcoming: null, past: null, team: null }; // id being edited, or null
const $ = id => document.getElementById(id);

// ── API ────────────────────────────────────────────────────────────────────
async function api(method, url, body = null) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) {
    opts.body = body;
  } else if (body) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const isJson = (res.headers.get('content-type') || '').includes('application/json');
  const payload = isJson ? await res.json() : null;
  if (!res.ok) throw new Error((payload && payload.error) || `Request failed (${res.status})`);
  return payload;
}

// ── Helpers ────────────────────────────────────────────────────────────────
function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// Times are stored as IST wall-clock text, so format them without converting.
function when(t) {
  return new Date(t).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function quizTimes(q) {
  if (!q.starts_at) return '';
  return `${when(q.starts_at)}${q.ends_at ? ' to ' + when(q.ends_at) : ''} IST`;
}

function showMsg(id, text, ok) {
  const el = $(id);
  if (!el) return;
  el.textContent = text;
  el.className = ok ? 'success-msg' : 'error-msg';
}

// ── Navigation ─────────────────────────────────────────────────────────────
function showPage(id) {
  document.querySelectorAll('.page').forEach(p => p.classList.toggle('active', p.id === 'page-' + id));
  document.querySelectorAll('nav [data-page]').forEach(b => b.classList.toggle('active', b.dataset.page === id));
  const liveQuiz = $('liveQuiz');
  if (id !== 'live' && liveQuiz) liveQuiz.innerHTML = '';
  if (id === 'settings') loadSettings();
  if (items[id]) load(id);
  window.scrollTo({ top: 0, behavior: 'instant' });
}

// ── Public rendering ───────────────────────────────────────────────────────
const statusLabel = { live: '● Live now', upcoming: 'Upcoming', closed: 'Closed' };

const hiddenClass = it => (it.visible === false ? 'is-hidden' : '');

const render = {
  upcoming(list) {
    if (!list.length) return `<p style="color:var(--silver);font-size:.85rem;">${esc($('upcomingGrid').dataset.empty)}</p>`;
    return `<div class="quiz-grid">${list.map(q => `
      <div class="quiz-card ${hiddenClass(q)}">
        ${q.poster_url ? `<img src="${esc(q.poster_url)}" class="quiz-poster-img" alt="${esc(q.title)} poster">` : '<div class="quiz-poster-placeholder">Event Poster</div>'}
        <div class="quiz-body">
          <span class="badge ${q.status}">${statusLabel[q.status]}</span>
          <div class="quiz-title">${esc(q.title)}</div>
          ${q.starts_at ? `<div class="quiz-when">${esc(quizTimes(q))}</div>` : ''}
          <div class="quiz-desc">${esc(q.description)}</div>
          <div class="quiz-actions">
            ${q.status === 'live' ? `<button class="btn-register btn-play" onclick="playQuiz(${q.id})">Play Now</button>` : ''}
            ${q.reg_link && q.status !== 'closed' ? `<a href="${esc(q.reg_link)}" target="_blank" rel="noopener" class="btn-register">Register Now</a>` : ''}
          </div>
          ${cardAdmin('upcoming', q)}
        </div>
      </div>`).join('')}</div>`;
  },
  past(list) {
    return `<div class="events-grid">${list.map(e => `
      <div class="event-card ${hiddenClass(e)}">
        <div>
          <div class="event-title">${esc(e.title)}</div>
          <div class="event-desc">${esc(e.description)}</div>
          ${cardAdmin('past', e)}
        </div>
        <div class="event-photos">
          ${e.photos.length
            ? e.photos.map(p => `<a href="${esc(p)}" target="_blank"><img src="${esc(p)}" class="event-photo" alt="${esc(e.title)} photo"></a>`).join('')
            : '<div class="event-photo-placeholder">No Photos</div>'}
        </div>
      </div>`).join('')}</div>`;
  },
  team(list) {
    return `<div class="team-grid">${list.map(m => `
      <div class="team-card ${hiddenClass(m)}">
        <div class="team-avatar-wrap">${m.photo ? `<img src="${esc(m.photo)}" alt="${esc(m.name)}">` : esc(m.name.charAt(0))}</div>
        <div class="team-name">${esc(m.name)}</div>
        <div class="team-role">${esc(m.role)}</div>
        ${cardAdmin('team', m)}
      </div>`).join('')}</div>`;
  },
};

async function load(kind) {
  const grid = $(kind + 'Grid');
  let data;
  try {
    data = await api('GET', '/api/' + kind);
  } catch (err) {
    // Keep what is on screen if a background refresh fails.
    if (grid && !items[kind].length) grid.innerHTML = `<p class="error-msg">Failed to load. (${esc(err.message)})</p>`;
    return;
  }
  items[kind] = data;
  // Only admins receive hidden entries; their cards are dimmed.
  if (grid) grid.innerHTML = render[kind](data);
  if (kind === 'upcoming') renderLiveStrip(data.filter(q => q.visible !== false));
}

// ── Live quiz ──────────────────────────────────────────────────────────────
function renderLiveStrip(list) {
  const strip = $('liveStrip');
  if (!strip) return;
  strip.innerHTML = list.filter(q => q.status === 'live').map(q => `
    <div class="live-row">
      <span><span class="badge live">● Live now</span>${esc(q.title)}</span>
      <button class="btn-register btn-play" onclick="playQuiz(${q.id})">Play Now</button>
    </div>`).join('');
}

function playQuiz(id) {
  const q = items.upcoming.find(i => i.id === id);
  const liveQuiz = $('liveQuiz');
  if (!q?.form_link || !liveQuiz || !$('page-live')) return;
  showPage('live');
  liveQuiz.innerHTML = `
    <h2 class="page-title">${esc(q.title)}</h2>
    ${q.ends_at ? `<p class="quiz-when">Closes ${esc(when(q.ends_at))} IST</p>` : ''}
    <p class="quiz-desc">${q.embed_link ? 'Form not loading, or asking you to sign in? Open it in a new tab.' : 'This quiz opens in Google Forms.'}</p>
    <a class="btn-register" href="${esc(q.form_link)}" target="_blank" rel="noopener">Open in Google Forms</a>
    ${q.embed_link ? `<iframe class="live-frame" src="${esc(q.embed_link)}" title="${esc(q.title)} quiz form"></iframe>` : ''}`;
}

// Pick up quizzes going live or closing. Pause while someone is taking a quiz.
setInterval(() => {
  if (!document.hidden && !$('page-live')?.classList.contains('active')) load('upcoming');
}, 30000);

const DEFAULT_FACTS = [
  { title: 'Venus has a longer day than year', text: 'Venus takes 243 Earth days to rotate once, but only 225 days to orbit the Sun.', source_label: 'NASA Science', source_url: 'https://science.nasa.gov/venus/venus-facts/' },
  { title: 'Wombats make cube-shaped poo', text: 'A wombat’s intestine squeezes its droppings into cubes, which helps them mark territory without the cubes rolling away.', source_label: 'Australian Wildlife Conservancy', source_url: 'https://www.australianwildlife.org/media/12382/download' },
  { title: 'Sharks are older than trees', text: 'Sharks have been swimming in Earth’s oceans for hundreds of millions of years—before the first trees appeared.', source_label: 'Smithsonian', source_url: 'https://www.smithsonianmag.com/smart-news/respect-sharks-are-older-than-trees-3818/' },
];

function factsSetting(raw) {
  const fallback = { facts: DEFAULT_FACTS.map(f => ({ ...f })) };
  try {
    const saved = JSON.parse(String(raw || '{}'));
    const facts = Array.isArray(saved.facts) && saved.facts.length === 3 ? saved.facts : fallback.facts;
    return { facts: facts.map((fact, i) => ({ ...fallback.facts[i], ...fact })) };
  } catch (err) {
    return fallback;
  }
}

function safeSourceUrl(url) {
  return /^https?:\/\//i.test(String(url || '')) ? String(url) : '';
}

function renderFacts() {
  const mount = document.querySelector('[data-facts-slot]');
  if (!mount || mount.dataset.factsRendered) return;
  mount.dataset.factsRendered = '1';
  const config = factsSetting(mount.dataset.factsSetting);
  mount.innerHTML = `
    <section class="facts-panel" aria-labelledby="facts-title">
      <div class="facts-heading">
        <div><p class="facts-kicker">Fresh from the curiosity desk</p><h2 class="facts-title" id="facts-title">Facts of the week</h2></div>
        <p class="facts-intro">One curious rabbit hole at a time.</p>
      </div>
      <div class="facts-carousel" data-facts-carousel role="region" aria-roledescription="carousel" aria-labelledby="facts-title" tabindex="0">
        <div class="facts-viewport" aria-live="polite">
        ${config.facts.map((fact, index) => {
          const source = safeSourceUrl(fact.source_url);
          return `<article id="fact-slide-${index}" class="fact-slide${index === 0 ? ' active' : ''}" data-fact-slide aria-roledescription="slide" aria-label="Fact ${index + 1} of ${config.facts.length}"${index === 0 ? '' : ' aria-hidden="true"'}>
            <div class="fact-slide-mark"><span class="fact-number">FACT 0${index + 1}</span><span class="fact-icon" aria-hidden="true">✦</span></div>
            <div class="fact-slide-copy"><h3 class="fact-card-title">${esc(fact.title)}</h3><p class="fact-card-text">${esc(fact.text)}</p></div>
            ${source ? `<a class="fact-source" href="${esc(source)}" target="_blank" rel="noopener noreferrer">Source: ${esc(fact.source_label || 'Read more')} ↗</a>` : ''}
          </article>`;
        }).join('')}
        </div>
        <div class="facts-controls">
          <button type="button" class="fact-nav" data-facts-prev aria-label="Show previous fact">&larr;<span>Previous</span></button>
          <div class="facts-dots" role="tablist" aria-label="Choose a fact">
            ${config.facts.map((fact, index) => `<button type="button" id="fact-dot-${index}" class="fact-dot${index === 0 ? ' active' : ''}" data-facts-dot="${index}" role="tab" aria-controls="fact-slide-${index}" aria-label="Show fact ${index + 1}: ${esc(fact.title)}" aria-selected="${index === 0 ? 'true' : 'false'}"></button>`).join('')}
          </div>
          <button type="button" class="fact-nav" data-facts-next aria-label="Show next fact"><span>Next</span>&rarr;</button>
        </div>
      </div>
      <p class="facts-hint">Use the arrows or ← → keys to browse</p>
    </section>`;
  const carousel = mount.querySelector('[data-facts-carousel]');
  const slides = [...mount.querySelectorAll('[data-fact-slide]')];
  const dots = [...mount.querySelectorAll('[data-facts-dot]')];
  let current = 0;

  function showFact(index) {
    current = (index + slides.length) % slides.length;
    slides.forEach((slide, i) => {
      const active = i === current;
      slide.classList.toggle('active', active);
      slide.setAttribute('aria-hidden', String(!active));
    });
    dots.forEach((dot, i) => {
      const active = i === current;
      dot.classList.toggle('active', active);
      dot.setAttribute('aria-selected', String(active));
      dot.tabIndex = active ? 0 : -1;
    });
  }

  mount.querySelector('[data-facts-prev]').addEventListener('click', () => showFact(current - 1));
  mount.querySelector('[data-facts-next]').addEventListener('click', () => showFact(current + 1));
  dots.forEach(dot => dot.addEventListener('click', () => showFact(Number(dot.dataset.factsDot))));
  carousel.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft') { event.preventDefault(); showFact(current - 1); }
    if (event.key === 'ArrowRight') { event.preventDefault(); showFact(current + 1); }
    if (event.key === 'Home') { event.preventDefault(); showFact(0); }
    if (event.key === 'End') { event.preventDefault(); showFact(slides.length - 1); }
  });
  showFact(0);
}

// ── Admin: quizzes, past events, team ──────────────────────────────────────
const forms = {
  upcoming: { label: 'Quiz', image: 'poster', imageKey: 'poster_url', fields: [
    ['title', 'Event title *', 'text'],
    ['description', 'Description', 'textarea'],
    ['reg_link', 'Registration link', 'url', 'Optional. Shown until the quiz closes.'],
    ['form_link', 'Google Form for the quiz', 'url', 'Paste the responder link (…/viewform or forms.gle/…). Visitors cannot see it until the quiz is live.'],
    ['starts_at', 'Goes live at (IST)', 'datetime-local', 'Optional. Leave empty to go live by hand.'],
    ['ends_at', 'Closes at (IST)', 'datetime-local', 'Optional.'],
  ] },
  past: { label: 'Event', fields: [
    ['title', 'Event title *', 'text'],
    ['description', 'Description', 'textarea'],
  ] },
  team: { label: 'Member', image: 'photo', imageKey: 'photo', fields: [
    ['name', 'Full name *', 'text'],
    ['role', 'Role / title', 'text'],
  ] },
};

function field([name, label, type, hint], value) {
  const input = type === 'textarea'
    ? `<textarea name="${name}" rows="${name === 'about_text' ? 14 : 4}">${esc(value)}</textarea>`
    : `<input type="${type}" name="${name}" value="${esc(value)}">`;
  return `<label class="field">${label}${input}${hint ? `<span class="hint">${hint}</span>` : ''}</label>`;
}

// "Add" button above the cards; load() then draws the controls on each card.
function renderAdmin(kind) {
  const panel = $(kind + 'Admin');
  if (!panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `
    <button class="btn-add" onclick="startEdit('${kind}',null)">+ Add ${forms[kind].label}</button>
    <span id="${kind}ListMsg" role="status"></span>`;
}

// Controls shown on a card, for admins only.
function cardAdmin(kind, it) {
  if (!isAdmin) return '';
  const list = items[kind], i = list.indexOf(it);
  return `
    <div class="card-admin">
      ${it.visible ? '' : '<span class="badge">Hidden from visitors</span>'}
      ${kind === 'upcoming' ? `<div class="admin-actions">${[['live', 'Go Live'], ['closed', 'Close'], ['schedule', 'Use Schedule']].map(([m, l]) =>
        `<button class="btn-small ${it.mode === m ? 'on' : ''}" aria-pressed="${it.mode === m}" onclick="act('${kind}','POST','${it.id}/mode',{mode:'${m}'})">${l}</button>`).join('')}</div>` : ''}
      <div class="admin-actions">
        <button class="btn-small" onclick="startEdit('${kind}',${it.id})">✎ Edit</button>
        <button class="btn-small" onclick="act('${kind}','POST','${it.id}/visible',{visible:${!it.visible}})">${it.visible ? 'Hide' : 'Show'}</button>
        <button class="btn-small" aria-label="Move earlier" ${i === 0 ? 'disabled' : ''} onclick="act('${kind}','POST','${it.id}/move',{direction:'up'})">↑</button>
        <button class="btn-small" aria-label="Move later" ${i === list.length - 1 ? 'disabled' : ''} onclick="act('${kind}','POST','${it.id}/move',{direction:'down'})">↓</button>
        <button class="btn-remove" onclick="removeItem('${kind}',${it.id})">Remove</button>
      </div>
    </div>`;
}

function renderForm(kind) {
  const f = forms[kind];
  const it = items[kind].find(i => i.id === editing[kind]) || { visible: true, photos: [] };
  const image = f.image ? `
      <label class="field">${f.image === 'poster' ? 'Poster image' : it.photo ? 'Replace photo' : 'Photo'}<input type="file" name="${f.image}" accept="image/*"></label>
      ${it[f.imageKey] ? `<div class="thumb"><img src="${esc(it[f.imageKey])}" alt="Current image"><label><input type="checkbox" name="remove_${f.image}" value="1"> Remove image</label></div>` : ''}` : `
      <label class="field">Add photos<input type="file" name="photos" accept="image/*" multiple></label>
      <div class="thumbs">${it.photos.map(p => `<div class="thumb"><img src="${esc(p)}" alt="Event photo"><label><input type="checkbox" name="remove_photos" value="${esc(p)}"> Remove</label></div>`).join('')}</div>`;
  $('editDialog').innerHTML = `
    <h2>${it.id ? 'Edit' : 'Add'} ${f.label}</h2>
    <form class="admin-form" onsubmit="saveItem(event,'${kind}')">
      ${f.fields.map(x => field(x, it[x[0]])).join('')}
      ${image}
      <label class="check"><input type="checkbox" name="visible" value="1" ${it.visible ? 'checked' : ''}> Show on website</label>
      <div class="form-actions">
        <button class="btn-add">${it.id ? 'Save Changes' : '+ Add ' + f.label}</button>
        <button type="button" class="btn-ghost" onclick="$('editDialog').close()">Cancel</button>
        <span id="${kind}Msg" role="status"></span>
      </div>
    </form>`;
}

function startEdit(kind, id) {
  editing[kind] = id;
  renderForm(kind);
  $('editDialog').showModal();
}

// Shrink photos before upload: Vercel rejects requests over 4.5 MB.
const MAX_UPLOAD = 4 * 1024 * 1024;

async function shrinkImage(file) {
  if (file.type === 'image/gif' || file.size < 300 * 1024) return file;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    return file; // not readable here; the server reports unsupported types
  }
  const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  const encode = type => new Promise(done => canvas.toBlob(done, type, 0.85));
  let blob = await encode('image/webp');
  // Browsers without WebP encoding return PNG; use JPEG unless transparency may matter.
  if (blob.type !== 'image/webp' && file.type !== 'image/png') blob = await encode('image/jpeg');
  if (blob.size >= file.size && /^image\/(png|jpeg|webp)$/.test(file.type)) return file;
  return new File([blob], 'photo.' + blob.type.split('/')[1], { type: blob.type });
}

async function shrinkUploads(fd) {
  let total = 0;
  for (const name of new Set(fd.keys())) {
    const values = fd.getAll(name);
    if (!values.some(v => v instanceof File && v.size)) continue;
    fd.delete(name);
    for (const value of values) {
      const file = await shrinkImage(value);
      total += file.size;
      fd.append(name, file);
    }
  }
  if (total > MAX_UPLOAD) throw new Error('These images are too large together. Add fewer at a time.');
}

async function saveItem(e, kind) {
  e.preventDefault();
  const fd = new FormData(e.target);
  if (!fd.has('visible')) fd.append('visible', '0');
  const id = editing[kind];
  const button = e.target.querySelector('.btn-add');
  button.disabled = true;
  try {
    await shrinkUploads(fd);
    await api(id ? 'PUT' : 'POST', `/api/${kind}${id ? '/' + id : ''}`, fd);
    $('editDialog').close();
    await load(kind);
    showMsg(kind + 'ListMsg', '✓ Saved', true);
  } catch (err) {
    button.disabled = false;
    showMsg(kind + 'Msg', err.message, false);
  }
}

async function act(kind, method, path, body) {
  try {
    await api(method, `/api/${kind}/${path}`, body);
    showMsg(kind + 'ListMsg', '', true);
    await load(kind);
  } catch (err) {
    showMsg(kind + 'ListMsg', err.message, false);
  }
}

async function removeItem(kind, id) {
  const it = items[kind].find(i => i.id === id);
  if (!confirm(`Remove "${it.title || it.name}" for good? To take it off the site but keep it, use Hide.`)) return;
  await act(kind, 'DELETE', String(id));
}

// ── Admin: site settings ───────────────────────────────────────────────────
const settingGroups = [
  ['Branding', [['brand_name', 'Club name *', 'text'], ['brand_sub', 'Line under club name', 'text'], ['page_title', 'Browser tab title', 'text'], ['logo', 'Club logo', 'image'], ['college_logo', 'College logo', 'image']]],
  ['Home', [['announcement', 'Announcement', 'textarea', 'Shown on the home page. Leave empty to hide.'], ['hero_eyebrow', 'Small line above title', 'text'], ['hero_title', 'Title, first line', 'text'], ['hero_title_italic', 'Title, second line (italic)', 'text'], ['hero_date', 'Line under title', 'text']]],
  ['About', [['show_about', 'Show this section', 'check'], ['about_label', 'Heading', 'text'], ['about_text', 'Text', 'textarea', 'Blank line starts a new paragraph. **Two stars** make bold.']]],
  ['Upcoming Quizzes page', [['show_upcoming', 'Show this page (turning it off also hides live quizzes)', 'check'], ['upcoming_nav', 'Menu name', 'text'], ['upcoming_title', 'Heading', 'text'], ['upcoming_subtitle', 'Subheading', 'text'], ['upcoming_empty', 'Text when there are no quizzes', 'text']]],
  ['Past Events page', [['show_past', 'Show this page', 'check'], ['past_nav', 'Menu name', 'text'], ['past_title', 'Heading', 'text'], ['past_subtitle', 'Subheading', 'text']]],
  ['Team page', [['show_team', 'Show this page', 'check'], ['team_nav', 'Menu name', 'text'], ['team_title', 'Heading', 'text'], ['team_subtitle', 'Subheading', 'text']]],
  ['Footer', [['footer_tagline', 'Tagline', 'text'], ['phone1', 'Phone 1', 'text', 'Leave empty to hide.'], ['phone2', 'Phone 2', 'text', 'Leave empty to hide.'], ['email', 'Email', 'email'], ['location', 'Location', 'textarea'], ['copyright', 'Copyright line', 'text'], ['footer_note', 'Bottom right line', 'text']]],
];

function settingField(f, value) {
  const [name, label, type] = f;
  if (type === 'check') return `<label class="check"><input type="checkbox" name="${name}" value="1" ${value === '1' ? 'checked' : ''}> ${label}</label>`;
  if (type === 'image') return `<div class="thumb"><img src="${esc(value)}" alt="Current ${label}"></div><label class="field">${label}<input type="file" name="${name}" accept="image/*"></label>`;
  return field(f, value);
}

function factSettingField(index, key, label, type, value, hint = '') {
  const name = `fact_${index}_${key}`;
  const control = type === 'textarea'
    ? `<textarea name="${name}" rows="3" required>${esc(value)}</textarea>`
    : `<input type="${type}" name="${name}" value="${esc(value)}" required>`;
  return `<label class="field">${label}${control}${hint ? `<span class="hint">${hint}</span>` : ''}</label>`;
}

function factsSettingsMarkup(facts) {
  return `<div class="admin-section" style="margin-top:0"><h3>Facts of the Week</h3>
    <p class="hint" style="margin-bottom:.75rem">Edit the three facts shown in the homepage carousel. Every fact should have a source link.</p>
    ${facts.map((fact, index) => `<fieldset class="facts-admin-item"><legend>Fact ${index + 1}</legend>
      ${factSettingField(index + 1, 'title', 'Title', 'text', fact.title)}
      ${factSettingField(index + 1, 'text', 'Fact text', 'textarea', fact.text)}
      ${factSettingField(index + 1, 'source_label', 'Source label', 'text', fact.source_label)}
      ${factSettingField(index + 1, 'source_url', 'Source URL', 'url', fact.source_url, 'Use a full https:// link.')}
    </fieldset>`).join('')}
  </div>`;
}

async function loadSettings() {
  const panel = $('settingsPanel');
  if (!panel) return;
  let s;
  try {
    s = await api('GET', '/api/settings');
  } catch (err) {
    panel.innerHTML = `<p class="error-msg">${esc(err.message)}</p>`;
    return;
  }
  const factConfig = factsSetting(s.facts_of_week);
  panel.innerHTML = `
    <h2 class="page-title">Site Settings</h2>
    <p class="page-subtitle">Everything visitors see</p>
    <form class="admin-form" onsubmit="saveSettings(event)">
      ${settingGroups.map(([title, fields]) => `
        <div class="admin-section" style="margin-top:0"><h3>${title}</h3>
          <div class="admin-form">${fields.map(f => settingField(f, s[f[0]])).join('')}</div>
        </div>`).join('')}
      ${factsSettingsMarkup(factConfig.facts)}
      <div class="form-actions"><button class="btn-primary">Save Settings</button><span id="settingsMsg" role="status"></span></div>
    </form>
    <div class="admin-section"><h3>Change Admin Password</h3>
      <form class="admin-form" onsubmit="savePassword(event)">
        <label class="field">Current password<input type="password" name="current" autocomplete="current-password" required></label>
        <label class="field">New password (10+ characters)<input type="password" name="new" autocomplete="new-password" minlength="10" required></label>
        <div class="form-actions"><button class="btn-add">Change Password</button><span id="passwordMsg" role="status"></span></div>
      </form>
    </div>`;
}

async function saveSettings(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  e.target.querySelectorAll('input[type=checkbox]').forEach(c => { if (!c.checked) fd.set(c.name, '0'); });
  const facts = [1, 2, 3].map(index => ({
    title: String(fd.get(`fact_${index}_title`) || '').trim(),
    text: String(fd.get(`fact_${index}_text`) || '').trim(),
    source_label: String(fd.get(`fact_${index}_source_label`) || '').trim(),
    source_url: String(fd.get(`fact_${index}_source_url`) || '').trim(),
  }));
  fd.set('facts_of_week', JSON.stringify({ facts }));
  try {
    await shrinkUploads(fd);
    await api('POST', '/api/settings', fd);
    location.reload(); // page text is rendered by the server
  } catch (err) {
    showMsg('settingsMsg', err.message, false);
  }
}

async function savePassword(e) {
  e.preventDefault();
  try {
    await api('POST', '/api/password', Object.fromEntries(new FormData(e.target)));
    e.target.reset();
    showMsg('passwordMsg', '✓ Password changed', true);
  } catch (err) {
    showMsg('passwordMsg', err.message, false);
  }
}

// ── Auth ───────────────────────────────────────────────────────────────────
function handleAdminBtn() {
  if (isAdmin) doLogout(); else openLoginModal();
}

function openLoginModal() {
  $('loginModal').classList.add('open');
  $('adminUser').focus();
}

function closeModal() {
  $('loginModal')?.classList.remove('open');
  const error = $('loginError');
  if (error) error.style.display = 'none';
  for (const id of ['adminUser', 'adminPass']) {
    const input = $(id);
    if (input) input.value = '';
  }
}

function enterAdmin() {
  isAdmin = true;
  document.body.classList.add('admin');
  $('adminBanner')?.classList.remove('hidden');
  $('settingsBtn')?.classList.remove('hidden');
  // Admin can still open pages that are switched off for visitors.
  document.querySelectorAll('nav [data-off]').forEach(b => b.classList.remove('hidden'));
  const button = $('adminBtn');
  if (button) {
    button.textContent = 'Log Out';
    button.classList.add('active-admin');
  }
}

async function doLogin() {
  try {
    await api('POST', '/api/login', { username: $('adminUser').value, password: $('adminPass').value });
  } catch (err) {
    $('loginError').textContent = err.message;
    $('loginError').style.display = 'block';
    return;
  }
  closeModal();
  enterAdmin();
  loadAll();
}

async function doLogout() {
  await api('POST', '/api/logout');
  location.reload();
}

// ── Init ───────────────────────────────────────────────────────────────────
async function loadAll() {
  await Promise.all(Object.keys(items).map(load));
  if (isAdmin) Object.keys(items).forEach(renderAdmin);
}

(async () => {
  try {
    if ((await api('GET', '/api/me')).is_admin) enterAdmin();
  } catch (err) {
    console.warn('Session check failed', err);
  }
  loadAll();
})();

// Keyboard & backdrop for modal
$('adminPass')?.addEventListener('keydown', e => { if (e.key === 'Enter') doLogin(); });
$('loginModal')?.addEventListener('click', e => { if (e.target === e.currentTarget) closeModal(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

renderFacts();
