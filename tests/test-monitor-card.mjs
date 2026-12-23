// Runs the example card in the pinned official button-card 7.1.1 release (MIT, tests/button-card-LICENSE.txt).
// The browser sees synthetic HA states only. No HA login or server required.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const config = JSON.parse(execFileSync('python3', ['-c',
  "import json,yaml; print(json.dumps(yaml.safe_load(open('examples/monitor.yaml'))))"], {cwd: fileURLToPath(new URL('..', import.meta.url))}));
const buttonCard = fileURLToPath(new URL('button-card-7.1.1.js', import.meta.url));
assert.equal(createHash('sha256').update(readFileSync(buttonCard)).digest('hex'),
  'c0a6266473621edb052170eb4a8793f634c568115e7ec0f9e928a64d3f290521', 'button-card is not the pinned 7.1.1 release');
const executablePath = process.env.HARG_BROWSER_EXECUTABLE;
const browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) });
const errors = [];
async function openCard(context) {
  const page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  page.setDefaultTimeout(5000);
  await page.route('**/*', route => route.fulfill({ contentType: 'text/html', body: '<body></body>' }));
  await page.goto('https://card.invalid/');
  await page.evaluate(() => {
    window.loadCardHelpers = async () => ({});
    // button-card hands every tap to the HA shell with this event.
    window.navigations = 0;
    window.addEventListener('hass-action', () => window.navigations++);
  });
  await page.addScriptTag({ path: buttonCard, type: 'module' });
  await page.evaluate(async config => {
    await customElements.whenDefined('button-card');
    const card = document.createElement('button-card');
    card.setConfig(config);
    document.body.append(card);
    window.show = (state, rows, attrs = {}, user = 'one') => {
      card.hass = { user: { id: user }, entities: {}, devices: {}, locale: {language: 'de'},
        config: {}, localize: x => x, states: state === null ? {} : { [config.entity]: {
          entity_id: config.entity, state, attributes: { Meldungen: rows, ...attrs }
        } } };
    };
    window.note = { id: 'vm.io', since: '2026-12-01', level: 'Hinweis', text: 'Disk', check: 'VM' };
    show('Hinweis', [note]);
  }, config);
  return page;
}
try {
  const page = await openCard(await browser.newContext());
  const title = page.locator('#state');
  const button = page.getByRole('button', { name: 'Gelesen', exact: true });
  await page.addStyleTag({ content: 'body{margin:0;font:16px Roboto,Arial,sans-serif} button-card{display:block}' });
  await page.evaluate(() => {
    // HA normally supplies the host box for ha-card.
    const root = document.querySelector('button-card').shadowRoot;
    const style = document.createElement('style');
    style.textContent = 'ha-card{display:block;box-sizing:border-box}';
    root.append(style);
  });
  assert.equal(config.tap_action.navigation_path, '/8125efad_hargassner_dashboard/ereignisse');
  assert.equal(config.hold_action.action, 'more-info');
  for (const width of [313, 319, 375, 501, 800]) {
    await page.setViewportSize({width, height: 800});
    await page.evaluate(() => show('Normal', []));
    assert.equal(await title.innerText(), 'Normal');
    assert.equal(await page.locator('#label').innerText(), 'Alles in Ordnung');
    const card = await page.locator('#card').boundingBox();
    assert.ok(card.height >= 100 && card.height <= 112, JSON.stringify(card));
    const cell = await page.locator('#img-cell').boundingBox();
    assert.equal(cell.width, 52);
    assert.equal((await page.locator('#icon').boundingBox()).width, 30);
    for (const id of ['name','state','label']) {
      const box = await page.locator('#' + id).boundingBox();
      assert.ok(box.x > cell.x + cell.width && box.x + box.width <= width);
      assert.ok(box.height <= (id === 'state' ? 28 : 19), id + ' wrapped at ' + width);
    }
    await page.evaluate(() => show('Hinweis', [{...note, text: 'Datenträger '.repeat(24)}]));
    await button.waitFor();
    assert.ok(await page.locator('#container').evaluate(el => el.scrollWidth <= el.clientWidth));
    assert.ok(await page.locator('.issue').evaluate(el => el.scrollWidth <= el.clientWidth));
  }
  await button.click();
  assert.equal(await title.innerText(), 'Normal');
  assert.equal(await page.locator('#label').innerText(), 'Keine neuen Meldungen');
  assert.equal(await page.locator('#icon').evaluate(el => getComputedStyle(el).color), 'rgb(67, 160, 71)');
  assert.equal(await page.locator('.issue, .chips, details, summary').count(), 0);
  assert.equal(await page.evaluate(() => window.navigations), 0);
  await page.evaluate(() => show('Hinweis', [{...note, text: 'Changed'}]));
  assert.equal(await title.innerText(), 'Normal');
  await page.evaluate(() => show('Störung', [{...note, level: 'Störung'}]));
  assert.equal(await title.innerText(), 'Störung');
  assert.equal(await button.count(), 0);
  await page.evaluate(() => show('Hinweis', [note], {}, 'two'));
  await button.waitFor();
  await page.evaluate(() => show('Hinweis', [{...note, since: '2026-12-02'}]));
  await button.waitFor();
  await page.evaluate(() => show('Normal', [{rule: 'quality.vm', check: 'VM', level: 'Unbekannt'}],
    {Prüfungen: {VM: 'Unbekannt'}}));
  assert.equal(await page.locator('.issue').count(), 0);
  await page.evaluate(() => show('Normal', [{check: 'Räume', level: 'Unbekannt'}]));
  assert.equal(await page.locator('.issue').count(), 0);
  await page.evaluate(() => show('Unbekannt', [{check: 'VM', level: 'Unbekannt', text: 'Missing'}]));
  assert.match(await page.locator('.issue').innerText(), /Missing/);
  await page.evaluate(() => show('Normal', [{check: 'Räume', level: 'Störung'}],
    {Raumüberwachung: {Modus: 'beobachten'}, Prüfungen: {Räume: 'Störung'}}));
  assert.equal(await page.locator('.issue').count(), 0);
  for (const [level, message, brief] of [
    ['Unbekannt', 'Die VM wird gerade gewartet und sendet nach dem Neustart wieder Betriebsdaten. Bis dahin ist der Zustand der Heizung unbekannt.', 'Wartung der VM'],
    ['Unbekannt', 'Die App wartet auf aktuelle Betriebsdaten der VM, bis dahin ist der Zustand der Heizung unbekannt.', 'Warte auf Betriebsdaten'],
    ['Störung', 'Die VM ist nicht erreichbar oder sendet keine aktuellen Betriebsdaten, deshalb ist der Zustand der Heizung unbekannt.', 'Keine aktuellen Daten von der VM']
  ]) {
    await page.evaluate(([level, text]) => show(level, [{code: 'vm_monitor_unavailable', level, text}],
      {Zusammenfassung: text, Wartung: false}), [level, message]);
    assert.equal(await title.innerText(), level);
    assert.equal(await page.locator('#label').innerText(), brief);
    assert.equal(await page.locator('.issue, .chips').count(), 0);
  }
  await page.evaluate(() => show('Hinweis', [{...note, since: '2026-12-03'}], {Zusammenfassung: note.text}));
  assert.equal(await page.getByText('Disk', {exact: true}).count(), 1);
  await button.waitFor();
  await page.evaluate(() => show('unavailable', [note]));
  assert.equal(await title.innerText(), 'Keine Daten');

  const failures = [];
  const check = async (name, run) => {
    const context = await browser.newContext({ hasTouch: true, isMobile: true, viewport: { width: 360, height: 740 }, timezoneId: 'Europe/Vienna' });
    try { await run(await openCard(context), context); console.log('ok - ' + name); }
    catch (error) { failures.push(name); console.error('not ok - ' + name + ': ' + error.message); }
    finally { await context.close(); }
  };
  const gelesen = p => p.getByRole('button', { name: 'Gelesen', exact: true });
  await check('first touch on Gelesen of a fresh page marks the notice', async p => {
    await gelesen(p).tap();
    await p.waitForFunction(() => localStorage.length === 1, null, { timeout: 2000 });
    await p.locator('.issue').waitFor({ state: 'detached' });
    assert.equal(await p.evaluate(() => window.navigations), 0);
    await p.locator('#name').tap();
    await p.waitForFunction(() => window.navigations === 1);
  });
  await check('checks add a row only for a Störung without its own row', async p => {
    await p.evaluate(() => show('Hinweis', [note], { Prüfungen: { VM: 'Hinweis', Benachrichtigungsdienst: 'Hinweis', Betriebsart: 'Hinweis' } }));
    assert.equal(await p.locator('.issue').count(), 1);
    await gelesen(p).click();
    assert.equal(await p.locator('.issue').count(), 0);
    await p.evaluate(() => show('Hinweis', [], { Prüfungen: { Betriebsart: 'Hinweis' }, Zusammenfassung: 'Kreis steht auf Hand' }));
    assert.equal(await p.locator('#state').innerText(), 'Hinweis');
    assert.equal(await p.locator('#label').innerText(), 'Kreis steht auf Hand');
    // A real fault stays visible, also beside a notice of the same check.
    await p.evaluate(() => show('Störung', [note], { Prüfungen: { VM: 'Störung', Kessel: 'Störung' }, Gründe: { Kessel: 'Kessel gestört' } }));
    assert.equal(await p.locator('#state').innerText(), 'Störung');
    assert.equal(await p.locator('.issue', { hasText: 'Kessel gestört' }).count(), 1);
    assert.equal(await p.locator('.issue').count(), 2);
    await p.evaluate(() => show('Störung', [{ check: 'Kessel', level: 'Störung', text: 'Zeile' }], { Prüfungen: { Kessel: 'Störung' } }));
    assert.equal(await p.locator('.issue').count(), 1);
  });
  for (const state of ['unknown', 'unavailable', null]) await check('no data is grey: ' + (state ?? 'missing entity'), async p => {
    await p.evaluate(state => show(state, []), state);
    assert.equal(await p.locator('#state').innerText(), 'Keine Daten');
    assert.equal(await p.locator('#icon').evaluate(el => getComputedStyle(el).color), 'rgb(158, 158, 158)');
    assert.equal(await p.locator('#card').evaluate(el => getComputedStyle(el).animationName), 'none');
  });
  await check('onset is a date and time that cannot go stale', async p => {
    await p.evaluate(() => show('Hinweis', [{ ...note, since: '2026-12-01T13:05:00Z' }]));
    assert.equal(await p.locator('.issue small').innerText(), 'seit 01.12., 14:05');
    await p.evaluate(() => show('Hinweis', [{ ...note, since: 'x' }]));
    assert.equal(await p.locator('.issue small').innerText(), '');
  });
  await check('a Hinweis without an id can be dismissed', async p => {
    const row = { check: 'Benachrichtigungsdienst', level: 'Hinweis', text: 'meldet sich nicht', since: '2026-12-01T13:05:00Z' };
    await p.evaluate(row => show('Hinweis', [row]), row);
    await p.getByRole('button', { name: 'Gelesen', exact: true }).tap();
    assert.equal(await p.locator('.issue').count(), 0);
    await p.evaluate(row => show('Hinweis', [{ ...row, since: '2026-12-02T13:05:00Z' }]), row);
    assert.equal(await p.locator('.issue').count(), 1);
  });
  await check('two tabs keep each other\'s marks', async (one, context) => {
    const two = await openCard(context);
    for (const p of [one, two]) await p.evaluate(() => show('Hinweis', [note, { ...note, id: 'other', check: 'Kessel' }]));
    await one.locator('.issue', { hasText: 'VM' }).getByRole('button').click();
    await two.locator('.issue', { hasText: 'Kessel' }).getByRole('button').click();
    assert.equal(await two.locator('.issue').count(), 0);
    const stored = await one.evaluate(() => JSON.parse(Object.values({ ...localStorage })[0]).map(k => JSON.parse(k)[0]).sort());
    assert.deepEqual(stored, ['other', 'vm.io']);
  });
  assert.deepEqual(failures, []);
  assert.deepEqual(errors, []);
  console.log('Monitor card passed');
} finally {
  await browser.close();
}
