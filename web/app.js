// Home, results and document views. Only server-escaped `snippet`/`body_html` go in as HTML.
const $ = (id) => document.getElementById(id);
const form = $('form'), input = $('q');
const number = new Intl.NumberFormat('en');
let latest = 0;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* private mode */ } },
};

async function getJSON(url) {
  const res = await fetch(url);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(body.message), body, { status: res.status });
  return body;
}

// Uppercase AND outside quotes forces all-words mode, so "Any word" has to remove it.
const withoutAnd = (q) => q.split(/(["“”])/) // parts at 0, 4, 8… are outside quotes
  .map((part, i) => (i % 4 ? part : part.replace(/(?<!\S)AND(?!\S)/g, ' ').replace(/ {2,}/g, ' ')))
  .join('').trim();

// Moves between views with one short glide where the browser can; instant otherwise.
function navigate(url) {
  history.pushState(null, '', url);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!document.startViewTransition || still) render();
  else document.startViewTransition(() => { render(); });
}

function go(params) {
  navigate('/search?' + new URLSearchParams(params));
}

function searchFor(q, mode) {
  if (!q.trim()) {
    input.value = '';
    input.placeholder = 'Type a word or phrase to search.';
    input.focus();
    return;
  }
  go({ q: mode === 'or' ? withoutAnd(q) : q, mode });
}

// Design.md §4.2: on the results page the search box sits in the top row.
function placeForm(inHeader) {
  if (inHeader === (form.parentElement.className === 'header')) return;
  const typing = document.activeElement === input;
  if (inHeader) document.querySelector('.header nav').before(form);
  else $('home').before(form);
  if (typing) input.focus();
}

function show({ home = false, search = false, doc = false }) {
  document.body.dataset.view = home ? 'home' : search ? 'search' : 'doc';
  $('heading').hidden = !home;
  $('home').hidden = !home;
  $('modes').hidden = !search;
  $('doc').hidden = !doc;
  $('results-heading').hidden = !search;
  placeForm(search || doc);
  document.body.classList.toggle('on-results', search);
  if (!search) {
    for (const id of ['trace', 'pages']) $(id).hidden = true;
    $('results').replaceChildren();
    $('count').textContent = '';
  }
}

function render() {
  const run = ++latest;
  const url = new URL(location.href);
  const q = url.searchParams.get('q');
  input.value = q || '';
  form.elements.mode.value = url.searchParams.get('mode') === 'and' ? 'and' : 'or';
  const docId = url.pathname.match(/^\/doc\/(.+)$/);
  if (docId) return renderDoc(run, docId[1], url.searchParams);
  if (url.pathname !== '/search' || !q) {
    document.title = 'Gloss';
    show({ home: true });
    return;
  }
  return renderSearch(run, url.searchParams);
}

async function renderSearch(run, params) {
  show({ search: true });
  const q = params.get('q');
  const mode = params.get('mode') === 'and' ? 'and' : 'or';
  document.title = q + ' - Gloss';
  form.elements.mode.value = mode;
  const slow = setTimeout(() => {
    $('results').classList.add('dimmed');
    $('trace').replaceChildren(el('p', { textContent: 'Searching…' }));
    $('trace').hidden = false;
  }, 300);
  try {
    const data = await getJSON('/api/search?' + new URLSearchParams(
      { q, mode, page: params.get('page') || '1' }));
    if (run !== latest) return;
    form.elements.mode.value = data.mode;
    showResults(q, data);
  } catch (error) {
    if (run === latest) showError(error);
  } finally {
    clearTimeout(slow);
    if (run === latest) $('results').classList.remove('dimmed');
  }
}

function showError(error) {
  $('trace').hidden = true;
  $('pages').hidden = true;
  $('count').textContent = '';
  const known = error.status && error.status < 500 && error.message;
  const box = el('div', {}, el('p', {
    textContent: known ? error.message : "Search isn't responding. Try again in a moment.",
  }));
  if (!known) box.append(el('button', { className: 'button', textContent: 'Search again', onclick: render }));
  $('results').replaceChildren(box);
  $('count').textContent = box.firstChild.textContent;
  box.firstChild.setAttribute('aria-hidden', 'true'); // the live region already says it
}

// The address as a person would read it: "Versailles,_Yvelines", not "%2C".
function readable(url) {
  const bare = url.replace(/^https?:\/\//, '');
  try { return decodeURIComponent(bare); } catch { return bare; }
}

function showResults(q, data) {
  showTrace(q, data);
  const words = data.terms.map((t) => t.word);
  // Stop words count inside a quoted phrase (TASKS.md spec fix 4).
  const allIgnored = data.terms.length > 0 && data.terms.every((t) => t.ignored) && !data.phrases.length;
  const list = data.results.map((r) => {
    const href = `/doc/${r.doc_id}?` + new URLSearchParams(
      { q, mode: data.mode, page: data.page });
    const snippet = el('p', { className: 'snippet' });
    snippet.innerHTML = r.snippet;
    return el('article', { className: 'result' },
      el('h2', {}, el('a', { href, textContent: r.title })),
      el('p', { className: 'url', textContent: readable(r.url) }),
      snippet);
  });

  let count = data.total === 1 ? '1 result' : `${number.format(data.total)} results`;
  if (!data.results.length) {
    count = '';
    const message = el('p');
    if (allIgnored) {
      message.textContent = `Every word in this query is too common to search on (${words.join(', ')}). Add a more specific word.`;
    } else if (data.total) {
      message.textContent = 'There are no results on this page.';
    } else if (data.mode === 'and') {
      const needed = data.terms.filter((t) => !t.ignored).map((t) => t.word);
      message.textContent = `No articles contain all of: ${needed.join(', ')}.`;
    } else {
      message.textContent = 'No articles match these words. Check the spelling or try fewer words.';
    }
    list.push(message);
    if (!allIgnored && data.mode === 'and') {
      list.push(el('button', { className: 'button', textContent: 'Switch to Any word', onclick: () => searchFor(q, 'or') }));
    }
  }
  // An empty count would leave screen readers silent, so announce the message instead.
  $('count').textContent = count || list[0].textContent;
  $('count').classList.toggle('hidden-text', !count);
  $('results').replaceChildren(...list);

  const total = Math.min(10, Math.ceil(data.total / 10));
  const link = (page, textContent, className) => el('a', {
    textContent, className, href: '/search?' + new URLSearchParams({ q, mode: data.mode, page }),
  });
  $('pages').hidden = total < 2;
  $('pages').replaceChildren(
    data.page > 1 ? link(data.page - 1, 'Previous', 'prev') : el('span'),
    el('span', { textContent: `Page ${data.page} of ${total}` }),
    data.page < total ? link(data.page + 1, 'Next', 'next') : el('span'));
}

function showTrace(q, data) {
  const trace = $('trace');
  trace.hidden = !data.terms.length && !data.phrases.length;

  const terms = el('dl', { className: 'terms' });
  // A quoted phrase shows as one unit below, so its words are listed only if also typed outside quotes.
  const wordsIn = (parts) => new Set(parts.join(' ').normalize('NFKC').toLowerCase().match(/[\p{L}\p{N}]+/gu));
  const parts = q.split(/["“”]/);
  const quoted = wordsIn(parts.filter((_, i) => i % 2));
  const unquoted = wordsIn(parts.filter((_, i) => !(i % 2)));
  for (const t of data.terms) {
    if (quoted.has(t.word) && !unquoted.has(t.word)) continue;
    terms.append(el('div', { className: 'term' },
      el('dt', {}, t.ignored ? el('s', { textContent: t.word }) : t.word),
      el('dd', {}, ...(t.ignored
        ? [el('span', { className: 'note', textContent: 'ignored' })]
        : ['→ ', t.df ? el('mark', { textContent: t.term }) : t.term,
          el('span', { className: 'df num', textContent: `matched ${number.format(t.df)}` })]))));
  }
  for (const p of data.phrases) {
    terms.append(el('div', { className: 'term' },
      el('dt', { textContent: `"${p.text}"` }),
      el('dd', { className: 'num', textContent: `checked positions in ${number.format(p.checked_docs)} ${p.checked_docs === 1 ? 'article' : 'articles'}` })));
  }

  const ms = (value) => `${Number(value).toFixed(1)} ms`;
  const t = data.timings_ms;
  const stages = el('ol', { className: 'stages num' },
    ...[['analyse', t.analyse], ['look up', t.lookup], ['score', t.score], ['snippets', t.snippets]]
      .map(([name, value]) => el('li', { textContent: `${name} ${ms(value)}` })));
  const total = el('p', { className: 'total num', textContent: `${ms(t.total)} total` });
  [...stages.children, total].forEach((node, i) => { node.style.animationDelay = `${i * 48}ms`; });

  const toggle = el('button', { className: 'text-button', type: 'button' });
  const apply = (hidden) => {
    trace.classList.toggle('collapsed', hidden);
    toggle.textContent = hidden ? 'How this search ran' : 'Hide details';
    toggle.setAttribute('aria-expanded', String(!hidden));
  };
  toggle.onclick = () => {
    const hidden = !trace.classList.contains('collapsed');
    store.set('trace-hidden', hidden ? '1' : '0');
    apply(hidden);
  };
  const timings = el('button', { className: 'text-button timings-button', type: 'button', textContent: 'Show timings' });
  timings.setAttribute('aria-expanded', 'false');
  timings.onclick = () => {
    const open = trace.classList.toggle('timings-open');
    timings.textContent = open ? 'Hide timings' : 'Show timings';
    timings.setAttribute('aria-expanded', String(open));
  };
  trace.classList.remove('timings-open');
  // Animate once, on arrival, not every time the trace is reopened.
  trace.classList.add('arriving');
  setTimeout(() => trace.classList.remove('arriving'), 600);
  apply(store.get('trace-hidden') !== '0');
  trace.replaceChildren(terms, stages, el('div', { className: 'trace-foot' }, total, timings, toggle));
}

async function renderDoc(run, id, params) {
  show({ doc: true });
  const q = params.get('q') || '';
  const doc = $('doc');
  const back = el('a', { textContent: q ? 'Back to results' : 'Back to search', href: q ? '/search?' + params : '/' });
  doc.replaceChildren(el('p', {}, back));
  try {
    const data = await getJSON(`/api/doc/${encodeURIComponent(id)}?` + new URLSearchParams(q ? { q } : {}));
    if (run !== latest) return;
    document.title = data.title + ' - Gloss';
    const body = el('div', { className: 'body' });
    body.innerHTML = data.body_html;
    const source = /^https?:\/\//.test(data.url)
      ? el('a', { href: data.url, textContent: 'Source article' }) : el('span');
    doc.append(el('h1', { className: 'title', textContent: data.title }),
      el('p', { className: 'url' }, source, ' · Text from Wikipedia, CC BY-SA 4.0.'), body);
  } catch (error) {
    if (run !== latest) return;
    const message = error.status && error.status < 500 && error.message;
    doc.append(el('p', { textContent: message || "Search isn't responding. Try again in a moment." }));
  }
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  searchFor(input.value, form.elements.mode.value);
});
$('modes').addEventListener('change', () => searchFor(input.value, form.elements.mode.value));

document.addEventListener('click', (event) => {
  const link = event.target.closest('a[href^="/search"], a[href^="/doc/"], a[href="/"]');
  if (!link || event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  scrollTo(0, 0);
  navigate(link.getAttribute('href'));
});
document.addEventListener('keydown', (event) => {
  if (event.key === '/' && document.activeElement !== input
      && !event.metaKey && !event.ctrlKey) {
    event.preventDefault();
    input.focus();
  }
});
addEventListener('popstate', render);

render();
// The long example would be cut off on a phone.
if (matchMedia('(max-width: 599px)').matches) input.placeholder = 'Search articles';
if (location.pathname === '/') input.focus();
