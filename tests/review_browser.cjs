// Optional developer test. Browser dependencies are not part of the skill.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const {spawn, execFileSync} = require('node:child_process')
const {once} = require('node:events')

async function main() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'wtm-review-'))
  const work = path.join(root, '笔记')
  const python = process.env.PYTHON || 'python'
  const cli = path.resolve(__dirname, '../scripts/flow.py')
  const flow = (op, ...args) => JSON.parse(execFileSync(python, ['-B', cli, op, '--work', work, ...args]))
  let server, browser
  try {
    const start = flow('start','--input',path.join(__dirname,'notebooks/inputs/C'),
      '--pages','1-2','--rule','daily','--review-mode','full','--library',path.join(root,'lib'))
    const plan = flow('plan','--workers','2','--target-pages','1')
    assert.deepEqual(plan.boundaries,[[1,2]])
    for (const p of start.page_list) {
      fs.copyFileSync(path.join(__dirname,'notebooks/reference/C/page-00'+p.page+'.json'),p.output_file)
    }
    flow('batch')
    server = spawn(python, ['-B',cli,'review','--serve','--boundaries','--work',work], {stdio:['ignore','pipe','inherit']})
    const url = await Promise.race([
      once(server.stdout,'data').then(([b])=>b.toString().trim()),
      once(server,'exit').then(()=>{throw Error('review server failed to start')})
    ])
    browser = await chromium.launch({channel:process.env.BROWSER_CHANNEL || undefined})
    const p = await browser.newPage({viewport:{width:1440,height:960}})
    const errors = []
    p.on('pageerror',e=>errors.push(e.message))
    p.setDefaultTimeout(10000)
    await p.goto(url)
    const first = p.locator('#p1')
    const second = p.locator('#p2')
    assert.equal(await first.locator('.mark').count(),2)
    assert.equal(await first.locator('.question').count(),2)
    assert.equal(await first.locator('.edges img').count(),2)
    assert(await second.locator('details[open]').getByText(/上一页 ·/).isVisible())
    await first.locator('.edges img').evaluateAll(images=>Promise.all(images.map(i=>i.decode())))
    assert((await first.locator('.excerpt').first().textContent()).includes('钥匙'))
    await second.locator('details img').first().evaluate(i=>i.decode())
    assert.equal(await second.locator('details img').first().getAttribute('src'),'../../pages/page-001.png')
    await p.evaluate(()=>window.scrollTo(0,0))
    await first.locator('.sheet img').evaluate(i=>i.decode())
    if (process.env.REVIEW_SCREENSHOT) await p.screenshot({path:process.env.REVIEW_SCREENSHOT})
    // Exercise the native-open button without launching a real desktop application.
    await p.route('**/checks/action',route=>{
      const data = route.request().postDataJSON()
      return data.action==='open' ? route.fulfill({json:{opened:true,file:'review-pages.md'}}) : route.continue()
    })
    await p.click('[data-action="open"]')
    await p.getByText(/已请求系统打开/).waitFor()
    const original = await first.locator('textarea').first().inputValue()
    await first.locator('textarea').first().fill('临时修改')
    assert(await first.locator('[data-action="keep"]').last().isDisabled())
    assert(await first.locator('[data-action="confirm"]').isDisabled())
    assert(!await first.locator('textarea').last().isEditable())
    await first.locator('[data-action="undo"]').first().click()
    assert.equal(await first.locator('textarea').first().inputValue(),original)
    assert(await first.locator('textarea').last().isEditable())
    await first.locator('textarea').first().fill('取书时间改为15:00。')
    await first.locator('[data-action="correct"]').first().click()
    await first.getByText('第 1 页 · 待确认 1 项').waitFor()
    await first.locator('[data-action="keep"]').click()
    await first.getByText('第 1 页 · 待确认 0 项').waitFor()
    for(const section of [first,second]) {
      await section.locator('[data-action="confirm"]').click()
      await section.getByText('本页已核对').waitFor()
    }
    const result = flow('finish')
    assert.equal(result.released,true)
    assert.deepEqual(result.boundaries,[[1,2]])
    assert.deepEqual(result.visual_review.checked,[1,2])
    assert.equal(result.open_questions,0)
    assert(fs.readFileSync(result.deliverable,'utf8').includes('取书时间改为15:00。'))
    for(const width of [360,768,1366]) {
      await p.setViewportSize({width,height:800})
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    }
    assert.deepEqual(errors,[])
    console.log('ok: boundary pair, previous page, doubt regions, correct, keep, confirm, release, mobile')
  } finally {
    if (browser) await browser.close()
    if (server && server.exitCode===null && !server.signalCode) {
      const done=once(server,'close')
      server.kill()
      await done
    }
    fs.rmSync(root,{recursive:true,force:true})
  }
}
main().catch(error=>{console.error(error);process.exitCode=1})
