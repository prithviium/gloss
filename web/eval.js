// Renders eval/results/summary.json. Every section is optional; nothing is ever invented.
// {"quality": [{"engine", "ndcg10", "recall100", "settings"}],   this engine first, Lucene second
//  "latency": [{"engine", "median_ms", "p95_ms"}],
//  "index": {"<label>": "<value>"}, "didnt_help": ["..."]}
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

// numeric: column indexes that are right-aligned
function table(caption, head, rows, numeric = []) {
  const cell = (tag, value, i, scope) => el(tag, {
    textContent: value, className: numeric.includes(i) ? 'right num' : '', ...(scope && { scope }),
  });
  return el('div', { className: 'scroll', tabIndex: 0 }, el('table', {},
    el('caption', { textContent: caption }),
    el('thead', {}, el('tr', {}, ...head.map((h, i) => cell('th', h, i, 'col')))),
    el('tbody', {}, ...rows.map((row) => el('tr', {},
      ...row.map((v, i) => cell(i ? 'td' : 'th', v, i, i ? '' : 'row')))))));
}

const fill = (id, ...nodes) => document.getElementById(id).replaceChildren(...nodes);

fetch('/results/summary.json').then((r) => (r.ok ? r.json() : {})).then((data) => {
  if (data.quality?.length) {
    const nodes = [table('SciFact', ['Engine', 'nDCG@10', 'Recall@100', 'Settings'],
      data.quality.map((q) => [q.engine, q.ndcg10.toFixed(3), q.recall100.toFixed(3), q.settings]), [1, 2])];
    if (data.quality.length > 1) {
      const diff = Math.abs(data.quality[0].ndcg10 - data.quality[1].ndcg10);
      nodes.push(el('p', { textContent: `Difference ${diff.toFixed(3)} nDCG@10, ${diff <= 0.01 ? 'inside' : 'outside'} the ±0.01 target.` }));
    }
    fill('quality', ...nodes);
  }

  if (data.latency?.length) {
    const max = Math.max(...data.latency.flatMap((l) => [l.median_ms, l.p95_ms])) || 1;
    const chart = [['median_ms', 'Median latency'], ['p95_ms', '95th-percentile latency']].map(([key, title]) =>
      el('div', { className: 'chart-group' }, el('div', { textContent: title }),
        ...data.latency.map((l) => {
          const bar = el('div', { className: 'bar' });
          bar.style.width = `${(l[key] / max) * 45}%`;
          return el('div', { className: 'bar-row' }, el('div', { className: 'bar-track' }, bar,
            el('span', { className: 'num', textContent: `${l.engine} ${l[key].toFixed(1)} ms` })));
        })));
    fill('latency', ...chart, table(['Latency in milliseconds', data.latency[0].corpus].filter(Boolean).join(': '), ['Engine', 'Median', '95th percentile'],
      data.latency.map((l) => [l.engine, l.median_ms.toFixed(1), l.p95_ms.toFixed(1)]), [1, 2]));
  }

  const index = Object.entries(data.index || {});
  if (index.length) fill('index', table('Index build', ['Measure', 'Value'], index, [1]));

  if (data.didnt_help?.length) {
    fill('didnt-help', el('ul', {}, ...data.didnt_help.map((t) => el('li', { textContent: t }))));
  }
}).catch(() => fill('quality', el('p', { textContent: "The results couldn't be loaded." })));
