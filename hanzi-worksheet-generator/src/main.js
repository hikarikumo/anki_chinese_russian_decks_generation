const $ = (id) => document.getElementById(id);
const preview = $('preview');
const cache = new Map();

function getChars(input) {
  const chars = [...input].filter(ch => /\p{Script=Han}/u.test(ch));
  return [...new Set(chars)];
}

async function loadCharacter(ch) {
  if (cache.has(ch)) return cache.get(ch);
  const url = `/data/${encodeURIComponent(ch)}.json`;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`No stroke data found for ${ch}`);
  const data = await response.json();
  cache.set(ch, data);
  return data;
}

function guideSvg(type) {
  if (type === 'plain') return '';
  const diagonal = type === 'mi' ? '<line class="diag" x1="0" y1="0" x2="100" y2="100"/><line class="diag" x1="100" y1="0" x2="0" y2="100"/>' : '';
  return `<svg class="grid-guide" viewBox="0 0 100 100" aria-hidden="true"><line x1="50" y1="0" x2="50" y2="100"/><line x1="0" y1="50" x2="100" y2="50"/>${diagonal}</svg>`;
}

function cellSvg(data, count, mode) {
  const paths = data.strokes.slice(0, count).map((d, i) => {
    let fill = '#222';
    if (mode === 'light') fill = '#b7bdc7';
    if (mode === 'progressive') fill = i === count - 1 ? '#333' : '#c8cdd5';
    return `<path d="${d}" fill="${fill}"/>`;
  }).join('');
  return `<svg viewBox="0 0 1024 1024" role="img" aria-label="${count} of ${data.strokes.length} strokes"><g transform="translate(0 900) scale(1 -1)">${paths}</g></svg>`;
}

function makeCell(inner, grid) {
  const el = document.createElement('div');
  el.className = 'hanzi-cell';
  el.innerHTML = `${inner}${guideSvg(grid)}`;
  return el;
}

function addCells(row, cells) { cells.forEach(cell => row.appendChild(cell)); }

function makeBlock(ch, data, settings) {
  const block = document.createElement('section');
  block.className = 'char-block';
  const heading = document.createElement('div');
  heading.className = 'char-heading';
  heading.textContent = `${ch} · ${data.strokes.length} strokes`;
  block.appendChild(heading);
  const row = document.createElement('div');
  row.className = 'cell-row';
  // One cumulative sample per stroke: 1 stroke, then 2, then 3, and so on.
  for (let n = 1; n <= data.strokes.length; n++) {
    row.appendChild(makeCell(cellSvg(data, n, settings.strokeColor), settings.grid));
  }
  // Add a complete, light tracing sample, then empty practice squares.
  row.appendChild(makeCell(cellSvg(data, data.strokes.length, 'light'), settings.grid));
  for (let n = 0; n < settings.blank; n++) row.appendChild(makeCell('', settings.grid));
  block.appendChild(row);
  return block;
}

function newSheet(pageNo) {
  const sheet = document.createElement('article');
  sheet.className = 'sheet';
  const head = document.createElement('div');
  head.className = 'sheet-head';
  head.innerHTML = `<strong>汉字书写练习 · Hanzi Writing Practice</strong><span>Page ${pageNo}</span>`;
  sheet.appendChild(head);
  return sheet;
}

async function generate() {
  const chars = getChars($('characters').value);
  if (!chars.length) { $('status').textContent = 'Enter at least one Chinese character.'; return; }
  $('generate').disabled = true;
  $('print').disabled = true;
  $('status').textContent = `Loading stroke data for ${chars.length} characters…`;
  preview.innerHTML = '';
  const settings = { grid: $('grid').value, blank: Number($('blank').value), strokeColor: $('strokeColor').value, cell: Number($('cell').value) };
  document.documentElement.style.setProperty('--cell', `${settings.cell}mm`);
  let sheet = newSheet(1), pageNo = 1, usedHeight = 0, missing = [];
  const usableHeight = 265;
  const cellsPerRow = Math.max(1, Math.floor(184 / settings.cell));
  preview.appendChild(sheet);
  for (let i = 0; i < chars.length; i++) {
    const ch = chars[i];
    $('status').textContent = `Processing ${i + 1}/${chars.length}: ${ch}`;
    try {
      const data = await loadCharacter(ch);
      // Estimate wrapped cell rows and keep each character block together.
      const totalCells = data.strokes.length + 1 + settings.blank;
      const blockHeight = Math.ceil(totalCells / cellsPerRow) * settings.cell + 11;
      if (usedHeight > 0 && usedHeight + blockHeight > usableHeight) {
        sheet = newSheet(++pageNo); preview.appendChild(sheet); usedHeight = 0;
      }
      sheet.appendChild(makeBlock(ch, data, settings));
      usedHeight += blockHeight;
    } catch (err) { missing.push(`${ch}: ${err.message}`); }
  }
  if (missing.length) {
    const note = document.createElement('div'); note.className = 'missing';
    note.textContent = `Missing stroke data: ${missing.join(' · ')}`;
    preview.appendChild(note);
  }
  $('status').textContent = `Done: ${chars.length - missing.length}/${chars.length} characters · ${pageNo} page(s)`;
  $('print').disabled = !preview.querySelector('.char-block');
  $('generate').disabled = false;
}

$('generate').addEventListener('click', generate);
$('print').addEventListener('click', () => window.print());
