'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const stages = ['detected', 'investigated', 'mitigated', 'resolved'];

function validateBrief(brief) {
  assert.ok(brief.title && brief.summary, 'The source must have a title and summary');
  assert.deepEqual(brief.events.map(({ stage }) => stage), stages, 'Expected four incident stages in order');
  let lastTime = '';
  for (const event of brief.events) {
    assert.match(event.time, /^(?:[01]\d|2[0-3]):[0-5]\d$/);
    assert.ok(event.time > lastTime, 'Update timestamps must increase');
    assert.ok(event.title && event.note, 'Each update needs a heading and note');
    lastTime = event.time;
  }
}

function notesFor(brief) {
  return [
    '# ' + brief.title,
    '',
    brief.summary,
    '',
    '## Timeline (UTC)',
    '',
    ...brief.events.map(({ time, title, note }) => '- **' + time + ' · ' + title + '** — ' + note),
    '',
    'Source: incident-source.png. Generated from the training incident page in Chromium.',
    '',
  ].join('\n');
}

function diagramFor(brief) {
  const labels = brief.events.map(({ stage, time, title }) => {
    const safeTitle = title.replace(/&/g, '&amp;').replace(/"/g, '&quot;')
      .replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return stage + '["' + time + ' ' + safeTitle + '"]';
  });
  return 'flowchart LR\n    ' + labels.join(' --> ') + '\n';
}

async function readIncident(page, source) {
  await page.goto(source, { waitUntil: 'load' });
  const title = (await page.locator('main h1').innerText()).trim();
  const summary = (await page.locator('[data-incident-summary]').innerText()).trim();
  const sections = page.locator('details[data-stage]');
  const events = [];

  for (const section of await sections.all()) {
    const note = section.locator('p');
    assert.equal(await note.isVisible(), false, 'The fixture should initially hide the update detail');
    await section.locator('summary').click();
    await note.waitFor({ state: 'visible' });
    events.push({
      stage: await section.getAttribute('data-stage'),
      time: await section.locator('time').getAttribute('datetime'),
      title: (await section.locator('summary span').innerText()).trim(),
      note: (await note.innerText()).trim(),
    });
  }
  const brief = { title, summary, events };
  validateBrief(brief);
  return brief;
}

async function run() {
  const { chromium } = require('playwright');
  const source = pathToFileURL(path.join(__dirname, 'incident.html')).href;
  const output = path.join(__dirname, 'out');
  const browser = await chromium.launch({ headless: true });

  try {
    const context = await browser.newContext({ viewport: { width: 1100, height: 900 } });
    await context.route(/^https?:\/\//, (route) => route.abort('blockedbyclient'));
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    console.log('BROWSER: Opened Chromium with external HTTP and HTTPS requests blocked by the agent.');
    const brief = await readIncident(page, source);
    console.log('READ: Opened four folded updates on the allowed training page.');
    await fs.mkdir(output, { recursive: true });
    await page.locator('#incident').screenshot({ path: path.join(output, 'incident-source.png') });

    const template = await fs.readFile(path.join(__dirname, 'report-template.html'), 'utf-8');
    const payload = JSON.stringify(brief).replace(/</g, '\\u003c');
    await Promise.all([
      fs.writeFile(path.join(output, 'incident-notes.md'), notesFor(brief)),
      fs.writeFile(path.join(output, 'incident-timeline.mmd'), diagramFor(brief)),
      fs.writeFile(path.join(output, 'incident-brief.html'), template.replace('__INCIDENT_DATA__', () => payload)),
    ]);
    console.log('WRITE: Saved notes, diagram, interactive brief, and source screenshot.');
  } finally {
    await browser.close();
  }
}

if (require.main === module) {
  run().catch((error) => { console.error(error.message); process.exitCode = 1; });
}

module.exports = { validateBrief, notesFor, diagramFor };
