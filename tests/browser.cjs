// Optional, developer-only. Run with Playwright resolvable and Python on PATH.
const {chromium} = require('playwright')
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const {spawn} = require('node:child_process')
const assert = require('node:assert/strict')
const {once} = require('node:events')

async function main() {
  const project = fs.mkdtempSync(path.join(os.tmpdir(), 'wtm-browser-'))
  fs.writeFileSync(path.join(project, 'project.json'), '{}')
  const server = spawn(process.env.PYTHON || 'python', [
    '-B', path.resolve(__dirname, '../scripts/studio.py'), '--port', '0', '--work', project
  ], {stdio: ['ignore', 'pipe', 'inherit']})
  let browser
  try {
    const url = await Promise.race([
      once(server.stdout, 'data').then(([value]) => value.toString().trim()),
      once(server, 'exit').then(() => { throw Error('Studio stopped before startup') })
    ])
    browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || undefined})
    const page = await browser.newPage({viewport: {width: 1420, height: 900}})
    const errors = []
    page.setDefaultTimeout(6000)
    page.on('pageerror', e => errors.push(e.message))
    await page.goto(url)
    await page.locator('#preview .katex').first().waitFor()
    await page.evaluate(() => document.fonts.ready)
    if (process.env.STUDIO_SCREENSHOT) await page.screenshot({path: process.env.STUDIO_SCREENSHOT})
    await page.selectOption('#profiles', 'preset:办公')
    await page.click('#add')
    await page.fill('#new-key', 'risk')
    await page.fill('#new-name', '风险')
    await page.selectOption('#new-parent', 'note')
    await page.click('#dialog-submit')
    await page.selectOption('#module-layout', 'template')
    await page.fill('#module-template', '**{{label}}** · {{body}}')
    await page.fill('#module-example', '<!-- wtm:risk 风险 -->\n延期 $x^2$\n<!-- /wtm:risk -->')
    await page.locator('#preview .katex').first().waitFor()
    await page.click('#tab-code')
    await page.waitForFunction(() => document.querySelector('#code').textContent.includes('**风险** · 延期 $x^2$'))
    const download = page.waitForEvent('download')
    await page.click('#export')
    const saved = JSON.parse(fs.readFileSync(await (await download).path(), 'utf8'))
    assert.equal(saved.modules.risk.parent, 'note')
    await page.click('#apply')
    await page.click('#dialog-submit')
    await page.waitForFunction(() => document.querySelector('#profiles').value === 'project')
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(project, 'style.json'), 'utf8')), saved)
    await page.reload()
    await page.locator('#preview .katex').first().waitFor()
    for (const width of [320, 390, 768, 1024, 1440]) {
      await page.setViewportSize({width, height: 800})
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), width)
    }
    assert.deepEqual(errors, [])
    console.log('ok: math, custom module, template, export, project apply, reload, responsive layout')
  } finally {
    if (browser) await browser.close()
    if (server.exitCode === null && !server.signalCode) {
      const exited = once(server, 'close')
      server.kill()
      await exited
    }
    fs.rmSync(project, {recursive: true, force: true})
  }
}

main().catch(error => { console.error(error); process.exitCode = 1 })
