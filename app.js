'use strict';

const byId = (id) => document.getElementById(id);
const form = byId('goal-form');
const goal = byId('goal');
const run = byId('run');
const state = byId('state');
const trace = byId('trace');
const scroll = byId('activity-scroll');
const result = byId('result');
const handoff = byId('handoff-download');
const focusWindow = byId('focus-window');
const presentation = byId('presentation-toggle');
const comparison = byId('comparison');
const comparisonToggle = byId('comparison-toggle');
comparisonToggle.addEventListener('click', () => comparison.showModal());
comparison.addEventListener('close', () => comparisonToggle.focus());
const presets = [...form.querySelectorAll('[data-example]')];
const examples = {
  handoff: goal.defaultValue,
  logs: form.querySelector('[data-example="logs"]').dataset.goal,
};
const toolLabels = {
  read_board: 'Read board',
  add_task: 'Add task',
  set_done: 'Update task',
  create_handoff: 'Create handoff',
};
let actionCount = 0;

function clearHandoff() {
  if (handoff.hasAttribute('href')) URL.revokeObjectURL(handoff.href);
  handoff.removeAttribute('href');
  handoff.hidden = true;
}

function setPresentation(active) {
  document.body.classList.toggle('presentation', active);
  presentation.setAttribute('aria-pressed', String(active));
}

setPresentation(location.hash === '#present');
presentation.addEventListener('click', () => {
  const active = !document.body.classList.contains('presentation');
  setPresentation(active);
  history.replaceState(null, '', active ? '#present' : location.pathname + location.search);
});

function syncPresets() {
  for (const button of presets) {
    button.setAttribute('aria-pressed', String(goal.value === examples[button.dataset.example]));
  }
}

for (const button of presets) {
  button.addEventListener('click', () => {
    goal.value = examples[button.dataset.example];
    syncPresets();
    goal.focus();
  });
}
goal.addEventListener('input', syncPresets);
goal.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    form.requestSubmit(run);
  }
});
syncPresets();

for (const openButton of document.querySelectorAll('[data-expand]')) {
  openButton.addEventListener('click', () => {
    const panel = byId(openButton.dataset.expand);
    const anchor = document.createComment('expanded panel');
    const closeButton = document.createElement('button');
    closeButton.className = 'expand';
    closeButton.type = 'button';
    closeButton.setAttribute('aria-label', 'Close expanded panel');
    closeButton.textContent = 'Close';
    closeButton.addEventListener('click', () => focusWindow.close());

    panel.before(anchor);
    openButton.replaceWith(closeButton);
    focusWindow.setAttribute('aria-labelledby', panel.getAttribute('aria-labelledby'));
    focusWindow.append(panel);
    focusWindow.showModal();
    closeButton.focus();
    focusWindow.addEventListener('close', () => {
      anchor.replaceWith(panel);
      closeButton.replaceWith(openButton);
      openButton.focus({preventScroll: true});
    }, {once: true});
  });
}

function showBoard(columns) {
  for (const name of ['todo', 'done']) {
    const list = byId(name);
    const titles = columns[name];
    const existing = new Map([...list.children].map((item) => [item.textContent, item]));
    const keep = new Set(titles);
    for (const [title, item] of existing) {
      if (!keep.has(title)) item.remove();
    }
    for (const [index, title] of titles.entries()) {
      const item = existing.get(title) ?? document.createElement('li');
      if (item.textContent !== title) item.textContent = title;
      if (list.children[index] !== item) list.insertBefore(item, list.children[index] ?? null);
    }
    byId(`${name}-count`).textContent = titles.length;
    byId(`${name}-empty`).hidden = titles.length > 0;
  }
}

function setState(kind, label) {
  state.dataset.state = kind;
  state.textContent = label;
}

function showAction(event) {
  const follow = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 24;
  const entry = document.createElement('li');
  entry.className = event.error ? 'entry entry-error' : 'entry';

  const marker = document.createElement('span');
  marker.className = 'entry-marker';
  marker.setAttribute('aria-hidden', 'true');
  marker.textContent = event.error ? '!' : String(actionCount + 1).padStart(2, '0');

  const body = document.createElement('div');
  const title = document.createElement('p');
  title.className = 'entry-title';
  title.textContent = toolLabels[event.name] ?? event.name;
  body.append(title);
  const detail = document.createElement('p');
  detail.className = 'entry-detail';
  if (event.error) {
    detail.textContent = [event.arguments?.title, event.error].filter(Boolean).join(' · ');
  } else if (event.artifact) {
    detail.textContent = event.artifact.name;
  } else if (event.name === 'read_board') {
    detail.textContent = `${event.columns.todo.length} to do · ${event.columns.done.length} done`;
  } else {
    const change = event.name === 'set_done' && event.changed
      ? (event.arguments.done ? 'Moved to Done' : 'Moved to To do')
      : '';
    detail.textContent = [event.arguments?.title, change, event.changed ? '' : 'Already set'].filter(Boolean).join(' · ');
  }
  if (detail.textContent) body.append(detail);
  entry.append(marker, body);
  byId('empty-trace').hidden = true;
  trace.append(entry);
  actionCount++;
  byId('step-count').textContent = `${actionCount} ${actionCount === 1 ? 'action' : 'actions'}`;
  if (event.columns) showBoard(event.columns);
  if (event.changed) clearHandoff();
  if (event.artifact) {
    clearHandoff();
    handoff.href = URL.createObjectURL(new Blob([event.artifact.content], {type: 'text/markdown;charset=utf-8'}));
    handoff.hidden = false;
  }
  if (follow) scroll.scrollTop = scroll.scrollHeight;
}

function showSummary(message) {
  const parts = message.split(/(\*\*[^*\n]+\*\*)/g);
  result.replaceChildren(...parts.map((part, index) => {
    if (index % 2 === 0) return document.createTextNode(part);
    const strong = document.createElement('strong');
    strong.textContent = part.slice(2, -2);
    return strong;
  }));
}

function handle(event) {
  switch (event.type) {
    case 'start':
      byId('model').textContent = event.model;
      setState('running', 'Agent running');
      break;
    case 'turn':
      byId('turn-count').textContent = `Model turn ${event.number}`;
      break;
    case 'tool':
      showAction(event);
      break;
    case 'done':
    case 'error': {
      const failed = event.type === 'error';
      setState(failed ? 'error' : 'done', failed ? 'Stopped' : 'Finished');
      const panel = byId('result-panel');
      panel.dataset.error = String(failed);
      panel.hidden = false;
      byId('result-title').textContent = failed ? 'Run stopped' : 'Agent summary';
      showSummary(event.message);
      break;
    }
  }
}

async function readEvents(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = '';
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      const lines = (pending + value).split('\n');
      pending = lines.pop();
      for (const line of lines) if (line.trim()) handle(JSON.parse(line));
    }
    if (pending.trim()) handle(JSON.parse(pending));
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (run.disabled) return;
  const prompt = goal.value.trim();
  if (!prompt) {
    goal.value = '';
    syncPresets();
    goal.reportValidity();
    return;
  }
  for (const control of [run, goal, ...presets]) control.disabled = true;
  byId('run-label').textContent = 'Running agent';
  setState('running', 'Starting browser');
  trace.replaceChildren();
  byId('empty-trace').hidden = false;
  byId('step-count').textContent = '0 actions';
  byId('turn-count').textContent = 'Opening board';
  byId('result-panel').hidden = true;
  result.textContent = '';
  clearHandoff();
  actionCount = 0;
  showBoard({todo: [], done: []});
  try {
    const response = await fetch('/run', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({goal: prompt}),
    });
    if (response.status === 409) throw new Error('An agent run is already in progress. Try again when it finishes.');
    if (!response.ok || !response.body) throw new Error(`Run request failed (HTTP ${response.status}).`);
    await readEvents(response);
    if (!result.textContent) throw new Error('The run ended before reporting a result.');
  } catch (error) {
    handle({type: 'error', message: error.message});
  } finally {
    byId('run-label').textContent = 'Run agent';
    for (const control of [run, goal, ...presets]) control.disabled = false;
  }
});
