const $ = id => document.getElementById(id)
const own = (object, key) => Object.hasOwn(object, key)
const copy = value => structuredClone(value)

function element(tag, text = '', className = '') {
  const item = document.createElement(tag)
  item.textContent = text
  item.className = className
  return item
}

function button(text, onClick, className = 'quiet') {
  const item = element('button', text, 'button ' + className)
  item.type = 'button'
  item.addEventListener('click', onClick)
  return item
}

const layouts = {plain: '普通段落', bold: '粗体标签', heading: '标题', quote: '引用块', alert: 'NOTE 提示框', template: '自定义模板'}
function markdownPreview(value) {
  const root = document.createDocumentFragment()
  if (!value.trim()) {
    root.append(element('p', '源稿为空。在「JSON」中输入内容。', 'empty-document'))
    return root
  }

  const math = []
  let token = 'WTMLATEX'
  while (value.includes(token)) token += 'X'
  const source = value
    .replace(/^> \[!NOTE\]\s*$/gm, '> **WTMNOTE**\n>')
    .replace(/^```mermaid[^\n]*\n[\s\S]*?^```\s*$|\$\$[\s\S]+?\$\$|(?<!\\)\$[^$\n]+?\$/gm, formula => {
      if (formula.startsWith('```mermaid')) return formula
      math.push(formula)
      return token + math.length + 'Z'
    })
  const options = {
    ALLOWED_TAGS: ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'span', 'blockquote', 'pre', 'code', 'strong', 'em', 'del', 'hr', 'a', 'ul', 'li', 'ol', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'br', 'img', 'input'],
    ALLOWED_ATTR: ['alt', 'style', 'rowspan', 'colspan', 'class', 'type', 'checked', 'disabled', 'start', 'title'],
    RETURN_DOM_FRAGMENT: true
  }
  const content = DOMPurify.sanitize(marked.parse(source, {gfm: true}), options)
  for (const item of content.querySelectorAll('[class]')) {
    if (!item.matches('pre > code.language-mermaid')) item.removeAttribute('class')
  }
  for (const item of content.querySelectorAll('[style]')) {
    const color = item.style.color
    item.removeAttribute('style')
    if (color) item.style.color = color
  }
  for (const image of content.querySelectorAll('img')) {
    image.replaceWith(element('em', '〔图片' + (image.alt ? ' · ' + image.alt : '') + '〕'))
  }
  for (const input of content.querySelectorAll('input')) {
    if (input.type !== 'checkbox') input.remove()
    else input.disabled = true
  }
  for (const table of content.querySelectorAll('table')) {
    const wrap = element('div', '', 'table-wrap')
    table.replaceWith(wrap)
    wrap.append(table)
  }
  for (const label of content.querySelectorAll('blockquote strong')) {
    if (label.textContent === 'WTMNOTE') {
      label.className = 'note-label'
      label.textContent = 'NOTE'
    }
  }
  const marker = new RegExp(token + '(\\d+)Z', 'g')
  const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT)
  const texts = []
  while (walker.nextNode()) texts.push(walker.currentNode)
  for (const text of texts) {
    const parts = text.data.split(marker)
    if (parts.length === 1) continue
    const inCode = text.parentElement?.closest('code, pre')
    const replacement = parts.map((part, index) => {
      if (index % 2 === 0) return part
      const formula = math[Number(part) - 1]
      if (inCode || !formula) return formula ?? part
      const block = formula.startsWith('$$')
      const size = block ? 2 : 1
      const mathNode = element('span', '', block ? 'math-block' : 'math-inline')
      katex.render(formula.slice(size, -size), mathNode, {displayMode: block, throwOnError: false, trust: false})
      return mathNode
    })
    text.replaceWith(...replacement)
  }
  root.append(content)
  return root
}

let mermaidReady
async function renderCharts(serial) {
  const nodes = document.querySelectorAll('#live-preview pre > code.language-mermaid')
  if (!nodes.length) return
  mermaidReady ??= new Promise((resolve,reject) => {
    const script = document.createElement('script')
    script.src = 'deps/mermaid.min.js'
    script.onload = () => resolve(window.mermaid)
    script.onerror = () => reject(Error('本地 Mermaid 加载失败'))
    document.head.append(script)
  })
  const engine = await mermaidReady
  if (serial !== requestSerial) return
  engine.initialize({startOnLoad:false, securityLevel:'strict', htmlLabels:false, suppressErrorRendering:true})
  for (const [i,node] of nodes.entries()) {
    const source = node.textContent.trim()
    if (!/^(flowchart|graph)\s+(TD|TB|BT|RL|LR)\b/i.test(source) || /%%\{|(?:^|;)\s*click\b/im.test(source)) throw Error('只支持静态流程图')
    for (const [j,target] of [node].entries()) {
      if (serial !== requestSerial) return
      const {svg} = await engine.render('chart'+serial+'x'+i+'x'+j,source)
      if (serial !== requestSerial) return
      const box = element('div','','table-wrap')
      box.innerHTML = svg
      target.parentElement.replaceWith(box)
    }
  }
}

function download(name, value, type = 'text/plain') {
  const link = element('a')
  link.href = URL.createObjectURL(new Blob([value], {type: type + ';charset=utf-8'}))
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1200)
}

const pretty = value => JSON.stringify(value, null, 2)
let db, rule, current, tab = 'preview', sourceMode = 'all', dirty = false
let changes = {}, shared = false, invalid = new Map(), result, requestSerial = 0, timer
const readonly = () => db.builtinRules.includes(rule.id)
const base = id => changes[id] ?? db.modules[id]
const definition = id => ({...base(id), ...rule.overrides[id]})
const candidates = () => ({...db.modules, ...changes})
const payload = () => ({rule, modules:changes})
const dialog = document.querySelector('dialog')
let notice
function toast(text) {
  const node = document.querySelector('output')
  node.hidden = false
  node.textContent = text
  clearTimeout(notice)
  notice = setTimeout(() => node.hidden = true, 4000)
}
async function api(path, data) {
  const response = await fetch(path, data && {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  })
  const body = await response.json()
  if (!response.ok) throw Error(body.error || '请求失败')
  return body
}
function field(parent, title, id, value, options, action, disabled = false) {
  const label = element('label', title)
  const control = element(options === true ? 'textarea' : options ? 'select' : 'input')
  if (options && options !== true) {
    for (const [key, name] of Object.entries(options)) control.add(new Option(name, key))
  }
  control.id = id
  control.value = value
  control.disabled = disabled
  if (action) control.addEventListener(control.tagName === 'SELECT' ? 'change' : 'input', () => action(control.value))
  label.append(control)
  parent.append(label)
  return control
}
function modal(title, action) {
  $('title').textContent = title
  $('fields').replaceChildren()
  $('problem').textContent = ''
  dialog.querySelector('form').onsubmit = e => {
    e.preventDefault()
    try {
      action()
      dialog.close()
    } catch (error) { $('problem').textContent = error.message }
  }
  dialog.showModal()
  return $('fields')
}
$('cancel').onclick = () => dialog.close()
dialog.onclose = () => $('fields').replaceChildren()
function identity(parent, name) {
  field(parent,'显示名称','new-name',name).required = true
  const key = field(parent,'英文 ID · 小写字母开头，可含数字、下划线和短横线','new-id','')
  key.required = true
  key.pattern = '[a-z][a-z0-9_\\-]{0,31}'
  key.maxLength = 32
  const focus = name ? key : $('new-name')
  focus.focus()
}
function newIdentity(items) {
  const id = $('new-id').value, name = $('new-name').value.trim()
  if (!name || id in items) throw Error('请填写名称，并使用未占用的 ID')
  return {id,name}
}
function switchRule(next, draft = false) {
  rule = copy(next)
  current = rule.modules[0]
  changes = {}
  invalid.clear()
  dirty = draft
  shared = false
  draw()
}
function discard() { return !dirty || confirm('离开会放弃尚未保存的规则和模块修改。继续吗？') }
$('profiles').onchange = e => {
  if (discard()) switchRule(db.rules[e.target.value])
  else e.target.value = rule.id
}
function newRule(clone) {
  if (!discard()) return
  const box = modal(clone ? '复刻规则' : '新建规则', () => {
    const id = $('from').value
    const initial = id ? db.rules[id] : {version:3,color:'default',modules:['text'],overrides:{}}
    switchRule({...initial, ...newIdentity(db.rules)}, true)
  })
  const entries = Object.entries(db.rules).map(([k,r])=>[k,r.name+' · '+k])
  field(box, '起点', 'from', clone ? rule.id : '', Object.fromEntries([['','空白 · 仅含正文'], ...entries]))
  identity(box,clone ? rule.name+' 副本' : '')
}
$('new').onclick = () => newRule(false)
$('clone').onclick = () => newRule(true)

function selectModule(id) {
  current = id
  shared = own(changes,id) && !rule.overrides[id]
  draw()
}
function addModule(clone) {
  const choices = Object.entries(candidates()).filter(([id]) => !rule.modules.includes(id))
  const box = modal(clone ? '复刻为独立模块' : '添加模块', () => {
    let id = clone ? '' : $('reference').value
    if (!id) {
      const info = newIdentity(candidates())
      id = info.id
      const original = clone ? copy(definition(current)) : {
        type:'content', cue:'识别原稿中的'+info.name+'段落。', layout:'bold', template:'',
        label:{mode:'default',value:info.name}, examples:[{[id]:'示例内容'}]
      }
      if (clone) {
        original.examples = original.examples.map(block => {
          if (typeof block === 'string') return {[id]:block}
          const {[current]:body,...fields} = block
          return {[id]:body,...fields}
        })
      }
      changes[id] = {...original,...info}
    }
    rule.modules.push(id)
    dirty = true
    selectModule(id)
  })
  if (!clone) {
    const entries = choices.map(([k,v])=>[k,'引用 · '+v.name+' / '+k])
    field(box,'选择模块','reference','',Object.fromEntries([['','新建内容模块'],...entries]), value => {
      for (const item of box.querySelectorAll('input')) {
        item.disabled = !!value
        item.parentElement.hidden = !!value
      }
    })
  }
  identity(box, clone ? definition(current).name+' 副本' : '')
}
$('add').onclick = () => addModule(false)
function removeModule() {
  if (!confirm('从本规则移除该模块及其局部修改？已保存的共享模块仍在库中。')) return
  rule.modules = rule.modules.filter(id => id !== current)
  delete rule.overrides[current]
  delete changes[current]
  invalid.delete(current)
  dirty = true
  selectModule(rule.modules[0])
}
function state() {
  $('origin').textContent = readonly() ? '内置 · 只读，复刻后可编辑' : dirty ? '● 有未保存的修改' : '用户库 · 已保存'
  $('add').disabled = readonly()
  $('clone').disabled = !own(db.rules,rule.id)
  $('save').disabled = readonly() || !dirty || !result
  $('export').disabled = !result
  if ($('clone-module')) $('clone-module').disabled = !result
}
function draw() {
  $('profiles').replaceChildren(...Object.values({...db.rules,[rule.id]:rule}).map(r=>new Option(r.name+' · '+r.id,r.id)))
  $('profiles').value = rule.id
  $('count').textContent = '模块  /  '+rule.modules.length
  $('modules').replaceChildren(...rule.modules.map(id=>{
    const node = button('',()=>selectModule(id),id === current ? 'active' : '')
    node.append(element('span',definition(id).name))
    node.dataset.module = id
    node.append(element('small',id))
    return node
  }))
  const settings = $('settings')
  settings.replaceChildren()
  field(settings,'规则名称','name',rule.name,null,value=>{rule.name=value;changed()},readonly())
  field(settings,'笔色处理','color',rule.color,{default:'按原稿着色',markers:'保留颜色标记',none:'去除笔色'},value=>{
    rule.color=value
    changed()
  }, readonly())
  drawEditor()
  schedule()
}
function changed() { dirty = true; schedule() }
function edit(key,value,refresh=false) {
  const target = shared ? (changes[current] ??= copy(base(current))) : (rule.overrides[current] ??= {})
  target[key] = value
  if ($('scope') && !shared) $('scope').disabled = true
  if ($('reset')) $('reset').hidden = !rule.overrides[current]
  if (key === 'name') {
    $('modules').querySelector('.active').firstChild.textContent = value
    $('editor').querySelector('h2').textContent = value
  }
  changed()
  if (refresh) drawEditor()
}
function drawEditor() {
  const box = $('editor'), item = definition(current), locked = readonly()
  const row = element('div','','row')
  row.append(element('h2',item.name),element('small',current))
  const downloadModule = button('导出模块',()=>download(current+'.json',pretty({[current]:definition(current)}),'application/json'))
  downloadModule.id = 'export-module'
  row.append(downloadModule)
  box.replaceChildren(row)
  if (!locked) {
    const clone = button('复刻模块',()=>addModule(true))
    clone.id = 'clone-module'
    row.append(clone)
    if (current !== 'text') row.append(button('移除',removeModule,'danger'))
    const order = element('div','','row')
    const index = rule.modules.indexOf(current)
    for (const [caption,delta] of [['上移',-1],['下移',1]]) {
      const next = index + delta
      const key = button(caption,()=>{
        rule.modules.splice(index,1)
        rule.modules.splice(next,0,current)
        dirty = true
        draw()
      })
      key.disabled = next < 0 || next >= rule.modules.length
      order.append(key)
    }
    box.append(order)
    if (!db.builtinModules.includes(current) && !rule.overrides[current]) {
      field(box,'修改范围','scope',shared?'shared':'local',{local:'仅本规则',shared:'共享模块 · 所有引用规则'},v=>{
        shared = v === 'shared'
        drawEditor()
      },invalid.has(current))
    } else {
      box.append(element('small','仅覆盖本规则，原模块保持不变。'))
    }
    const reset = button('恢复引用',()=>{
      delete rule.overrides[current]
      invalid.delete(current)
      dirty = true
      draw()
    })
    reset.id = 'reset'
    reset.hidden = !rule.overrides[current]
    box.append(reset)
  }
  const input = (title,key,options,action) => field(box,title,key,item[key],options,action || (v=>edit(key,v)),locked)
  if (!locked) field(box,'模块名称','module-name',item.name,null,v=>edit('name',v))
  input('识别提示','cue',true)
  {
    const {mode,value} = item.label
    field(box,'标签策略','mode',mode,{source:'沿用原稿',default:'缺省时补标签',fixed:'固定标签',hidden:'隐藏标签'},
      mode=>edit('label',{mode,value:['default','fixed'].includes(mode)?value||item.name:''},true),locked)
    if (['fixed','default'].includes(mode)) field(box,'标签文字','label',value,null,value=>edit('label',{mode,value}),locked)
    input('版式','layout',layouts,v=>{
      edit('template',v === 'template' ? '**{{label}}** · {{body}}' : '')
      edit('layout',v,true)
    })
    if (item.layout === 'template') input('模板 · {{body}} 必填，{{label}} 可选','template',true)
  }
  field(box,'模块示例 · JSON 数组','examples-json',invalid.get(current) ?? pretty(item.examples),true,v=>{
    try {
      const blocks = JSON.parse(v)
      invalid.delete(current)
      edit('examples',blocks)
    } catch {
      invalid.set(current,v)
      changed()
    }
  },locked)
  box.append(element('small','公式写在文本中。整块笔色用 ink，局部用【【red:内容】】，疑点填入 doubt。'))
}

function diagnostics(message,error = false) {
  $('diagnostics').textContent = message
  $('diagnostics').className = error ? 'error' : ''
}
function output() {
  if (tab === 'json') return ['page.json',$('json-source').value]
  if (['preview','markdown'].includes(tab)) return ['preview.md',result?.markdown]
  return [tab,result?.artifacts[tab]]
}
function showTab(next) {
  const returning = tab !== 'preview' && next === 'preview'
  tab = next
  for (const node of $('tabs').children) node.classList.toggle('active',node.dataset.tab === next)
  $('live-preview').hidden = next !== 'preview'
  $('json-source').hidden = next !== 'json'
  $('code').hidden = ['preview','json'].includes(next)
  const [name,value] = output()
  $('code').textContent = $('code').hidden ? '' : value ?? ''
  $('download').disabled = value == null
  $('download').title = name
  if (returning && result?.markdown?.includes('```mermaid')) schedule()
}
function schedule() {
  const serial = ++requestSerial
  clearTimeout(timer)
  result = null
  state()
  showTab(tab)
  diagnostics('正在检查…')
  timer = setTimeout(async()=>{
    try {
      if (invalid.size) throw Error('请检查模块示例 JSON · '+[...invalid.keys()].join('、'))
      const source = sourceMode === 'custom' ? $('json-source').value :
        sourceMode === 'single' ? pretty(definition(current).examples) : null
      const response = await api('/render',{...payload(),source})
      if (serial !== requestSerial) return
      result = response
      if (sourceMode !== 'custom') $('json-source').value = result.source
      state()
      showTab(tab)
      if (result.previewError) throw Error(result.previewError)
      $('live-preview').replaceChildren(markdownPreview(result.markdown))
      diagnostics(({custom:'试排稿 · 不随规则保存',single:'当前模块示例',all:'全套模块示例'})[sourceMode] +
        (result.warnings.length ? ' · '+result.warnings.join(' · ') : ' · 已更新'))
      if (tab === 'preview') await renderCharts(serial)
    } catch (error) {
      if (serial !== requestSerial) return
      if (!result?.markdown) $('live-preview').replaceChildren()
      diagnostics(error.message,true)
    }
  },165)
}
for (const node of $('tabs').children) node.onclick = ()=>showTab(node.dataset.tab)
$('json-source').oninput = () => {sourceMode = 'custom';schedule()}
function sample(mode) {
  if (sourceMode === 'custom' && !confirm('用示例替换当前试排稿？')) return
  sourceMode = mode
  schedule()
}
$('single').onclick = ()=>sample('single')
$('examples').onclick = ()=>sample('all')
$('open-json').onclick = ()=>$('file').click()
$('file').onchange = async()=>{
  const file = $('file').files[0]
  if (!file) return
  $('file').value = ''
  if (file.size > 480000) return toast('文件超过 480 KB')
  $('json-source').value = await file.text()
  showTab('json')
  $('json-source').oninput()
}
$('download').onclick = ()=>download(...output())
$('export').onclick = ()=>download(rule.id+'.json',pretty(result.profile),'application/json')
$('save').onclick = async()=>{
  const affected = Object.values(db.rules).filter(r=>r.id !== rule.id && r.modules.some(id=>own(changes,id)))
  if (affected.length && !confirm('共享模块也会更新以下规则：'+affected.map(r=>r.name).join('、')+'。继续保存吗？')) return
  document.querySelector('main').inert = document.querySelector('header').inert = true
  try {
    await api('/save',payload())
    db = await api('/config')
    const key = current
    switchRule(db.rules[rule.id])
    selectModule(key)
    toast('已保存到用户库，并生成 Agent 文档、手册和 Schema')
  } catch (error) { toast(error.message) }
  finally { document.querySelector('main').inert = document.querySelector('header').inert = false }
}
window.onbeforeunload = e=>{if (dirty) {e.preventDefault();e.returnValue = true}}
api('/config').then(config=>{
  db = config
  switchRule(db.rules.study)
}).catch(error=>diagnostics(error.message,true))
