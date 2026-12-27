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
  const server = spawn(process.env.PYTHON || 'python', [
    '-B', path.resolve(__dirname, '../scripts/studio.py'), '--port', '0', '--library', project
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
    const click = id => page.click('#'+id)
    const tab = key => page.click('[data-tab="'+key+'"]')
    const wait = () => page.waitForSelector('#export:enabled')
    const submit = async (id,name) => {
      await page.fill('#new-id',id)
      await page.fill('#new-name',name)
      await click('submit')
    }
    const save = async () => {
      await click('save')
      await page.waitForSelector('#origin:text("已保存")')
      await wait()
    }
    await wait()
    assert.deepEqual(await page.locator('#tabs button').allTextContents(),['Markdown','JSON','Agent 文档'])
    assert.equal(await page.locator('#tabs [aria-pressed="true"]').innerText(),'Markdown')
    assert.equal(await page.getAttribute('#single','aria-pressed'),'true')
    assert.equal(await page.locator('#open-json,input[type=file]').count(),0)
    const text = JSON.parse(await page.inputValue('#examples-json'))
    assert.equal(await page.textContent('#code'),text.join('\n\n'))
    assert.equal(await page.locator('[src^="deps/"],[href^="deps/"]').count(),0)
    assert.ok(await page.isDisabled('#save') && await page.isDisabled('#cue'))
    if (process.env.STUDIO_SCREENSHOT) await page.screenshot({path:process.env.STUDIO_SCREENSHOT})
    await click('examples')
    await wait()
    assert.equal(await page.getAttribute('#examples','aria-pressed'),'true')
    assert((await page.textContent('#code')).length > text.join('\n\n').length)
    await page.selectOption('#profiles','daily')
    await wait()
    for (const key of ['RULE.md','markdown']) {
      await tab(key)
      assert.ok((await page.innerText('#code')).trim())
    }
    await click('clone')
    await submit('journal','日志')
    await click('add')
    await submit('risk','风险')
    await page.selectOption('#layout','template')
    await page.fill('#template','**{{label}}** · {{body}}')
    await page.fill('#examples-json',JSON.stringify([{risk:'进度 $x^2$'}]))
    await click('single')
    await wait()
    assert((await page.textContent('#code')).includes('**风险** · 进度 $x^2$'))
    await tab('json')
    await page.fill('#json-source','[')
    await page.waitForSelector('#diagnostics.error')
    assert(await page.isDisabled('#open-reader'))
    await page.fill('#json-source','["私密稿"]')
    await wait()
    const opened = []
    await page.route('**/open',route=>{
      opened.push(route.request().postDataJSON())
      return route.fulfill({json:{opened:true}})
    })
    await click('open-reader')
    await page.locator('output:text("已请求默认阅读器")').waitFor()
    assert.equal(opened[0].source,'["私密稿"]')
    assert.equal(opened[0].rule.id,'journal')
    await save()
    for (const name of ['rule.json','schema.json','RULE.md','GUIDE.md']) {
      assert(!fs.readFileSync(path.join(project,'rules','journal',name),'utf8').includes('私密稿'))
    }
    const download = page.waitForEvent('download')
    await click('export')
    const profile = JSON.parse(fs.readFileSync(await (await download).path(),'utf8'))
    assert.equal(profile.modules.at(-1).layout,'template')
    await click('new')
    await submit('extra','其他')
    await click('add')
    await page.selectOption('#reference','risk')
    await click('submit')
    await page.selectOption('#mode','hidden')
    await save()
    await page.reload()
    await page.selectOption('#profiles','extra')
    await page.click('[data-module="risk"]')
    assert.equal(await page.inputValue('#mode'),'hidden')
    assert.ok(!(await page.inputValue('#json-source')).includes('私密稿'))
    await page.getByText('复刻模块',{exact:true}).click()
    await submit('warning','警告')
    await save()
    await page.click('[data-module="text"]')
    await wait()
    await click('clone-module')
    await submit('prose','段落')
    await wait()
    assert.equal(JSON.parse(await page.inputValue('#examples-json'))[0].prose,text[0])
    await page.getByText('上移',{exact:true}).click()
    await wait()
    await save()
    const current = JSON.parse(fs.readFileSync(path.join(project,'rules','extra','rule.json'),'utf8'))
    assert.equal(current.modules.at(-2),'prose')
    const moduleExport = page.waitForEvent('download')
    await click('export-module')
    assert.ok((await moduleExport).suggestedFilename().endsWith('.json'))
    for (const width of [320,390,768,1024,1440]) {
      await page.setViewportSize({width,height:800})
      assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),String(width))
    }
    assert.deepEqual(errors,[])
    console.log('ok: Markdown and sample selection, reader request, rules, module sharing and cloning, docs, privacy, reload, mobile')
  } finally {
    if (browser) await browser.close()
    if (server.exitCode === null && !server.signalCode) {
      const exited = once(server, 'close')
      server.kill()
      await exited
    }
    fs.rmSync(project, {recursive:true, force:true})
  }
}
main().catch(error => {console.error(error); process.exitCode = 1})
