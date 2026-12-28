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
function download(name, value, type = 'text/plain') {
  const link = element('a')
  link.href = URL.createObjectURL(value instanceof Blob ? value : new Blob([value], {type: type + ';charset=utf-8'}))
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1200)
}

const pretty = value => JSON.stringify(value, null, 2)
let db, rule, current, tab = 'markdown', sourceMode = 'single', dirty = false
let changes = {}, shared = false, invalid = new Map(), result, requestSerial = 0, timer
const readonly = () => db.builtinRules.includes(rule.id)
const base = id => changes[id] ?? db.modules[id]
const definition = id => ({...base(id), ...rule.overrides[id]})
const candidates = () => ({...db.modules, ...changes})
const payload = () => ({rule, modules:changes})
const previewPayload = () => ({...payload(),
  source:sourceMode === 'custom' ? $('json-source').value : null,
  sampleModule:sourceMode === 'single' ? current : null})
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
  const response = await fetch('.' + path, data && {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  })
  if (response.ok && response.headers.get('content-type') === 'application/zip') return response.blob()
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
  if (sourceMode !== 'custom') sourceMode = 'single'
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

function defaultRule() {
  const linked = db.initialRule && own(db.rules,db.initialRule)
  if (db.initialRule) {
    $('project-hint').hidden = false
    $('project-hint').textContent = linked
      ? '修改规则库不会改变当前项目的规则快照。'
      : '用户库中没有「'+db.initialRule+'」。当前项目仍使用原有规则快照。'
  }
  return linked ? db.rules[db.initialRule] : db.rules.study
}
$('delete-rule').onclick = async()=>{
  if (readonly()) return
  const saved = db.rules[rule.id]
  if (!saved) {
    if (confirm('放弃尚未保存的规则「'+rule.name+'」和本次模块修改？')) switchRule(defaultRule())
    return
  }
  const message = '删除规则「'+saved.name+'」 ('+saved.id+')？\n规则会移至用户库的 trash 文件夹。共享模块和已有项目会保留。'
  if (!confirm(message+(dirty ? '\n未保存的修改将丢失。' : ''))) return
  document.querySelector('main').inert = document.querySelector('header').inert = true
  try {
    await api('/delete',{rule:saved})
    delete db.rules[saved.id]
    switchRule(defaultRule())
    toast('已移至用户库的 trash 文件夹 · '+saved.name)
  } catch (error) { toast(error.message) }
  finally { document.querySelector('main').inert = document.querySelector('header').inert = false }
}

function selectModule(id) {
  current = id
  if (sourceMode !== 'custom') sourceMode = 'single'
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
  $('delete-rule').hidden = readonly()
  $('delete-rule').textContent = own(db.rules,rule.id) ? '删除规则' : '放弃草稿'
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
  if (!locked) box.append(element('small','示例用于试排，保存后会写入规则。请勿填入私人笔记。'))
}

function diagnostics(message,error = false) {
  $('diagnostics').textContent = message
  $('diagnostics').className = error ? 'error' : ''
}
function output() {
  if (tab === 'json') return ['page.json',$('json-source').value]
  if (tab === 'markdown') return [result?.illustrated ? 'preview.zip' : 'preview.md',result?.markdown]
  return ['RULE.md',result?.instructions]
}
function showTab(next) {
  tab = next
  for (const node of $('tabs').children) node.setAttribute('aria-pressed',node.dataset.tab === next)
  $('single').setAttribute('aria-pressed',sourceMode === 'single')
  $('examples').setAttribute('aria-pressed',sourceMode === 'all')
  const doc = next === 'RULE.md'
  $('samples').hidden = $('open-reader').hidden = doc
  const editor = $('agent-document')
  editor.hidden = $('doc-tools').hidden = $('doc-help').hidden = !doc
  if (doc) {
    const manual = own(rule,'agent_document')
    const value = manual ? rule.agent_document : result?.instructions ?? ''
    if (editor.value !== value) editor.value = value
    editor.readOnly = readonly() || (!manual && !result)
    $('doc-mode').textContent = readonly() ? '内置文档 · 只读' : manual ? '自定义文档' : '自动生成'
    $('reset-doc').hidden = readonly() || !manual
    $('doc-help').textContent = readonly() ? '如需编辑，请先复刻规则。' :
      manual ? '保存规则后，新项目会使用这份文档。修改模块时，请同步更新文档。' :
        '文档随模块生成。直接编辑即可改用自定义文档。'
  }
  $('open-reader').disabled = !result?.markdown
  $('json-source').hidden = next !== 'json'
  $('code').hidden = next !== 'markdown'
  const [name,value] = output()
  $('code').textContent = $('code').hidden ? '' : value ?? ''
  $('download').disabled = value == null
  $('download').title = name
  $('download-label').textContent = name === 'preview.zip' ? '下载 ZIP' : '下载'
  if (result) {
    if (next === 'RULE.md') diagnostics('')
    else if (result.previewError) diagnostics(result.previewError,true)
    else {
      const hints = sourceMode === 'custom' ? ['试排稿不会随规则保存。'] : []
      diagnostics([...hints,...result.warnings].join(' · '))
    }
  }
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
      const response = await api('/render',previewPayload())
      if (serial !== requestSerial) return
      result = response
      if (sourceMode !== 'custom') $('json-source').value = result.source
      state()
      showTab(tab)
    } catch (error) {
      if (serial !== requestSerial) return
      diagnostics(error.message,true)
    }
  },165)
}
for (const node of $('tabs').children) node.onclick = ()=>showTab(node.dataset.tab)
$('json-source').oninput = () => {sourceMode = 'custom';schedule()}
$('agent-document').oninput = e=>{
  if (readonly()) return
  rule.agent_document = e.target.value
  changed()
}
$('reset-doc').onclick = ()=>{
  if (readonly() || !confirm('用当前模块自动生成的内容替换手写文档？保存规则后生效。')) return
  delete rule.agent_document
  changed()
}
function sample(mode) {
  if (sourceMode === 'custom' && !confirm('用示例替换当前试排稿？')) return
  sourceMode = mode
  schedule()
}
$('single').onclick = ()=>sample('single')
$('examples').onclick = ()=>sample('all')
$('open-reader').onclick = async()=>{
  $('open-reader').disabled = true
  try {
    await api('/open',previewPayload())
    toast('已请求默认阅读器打开临时副本')
  } catch (error) { toast(error.message+'，也可以下载 Markdown 后自行打开。') }
  finally { $('open-reader').disabled = !result?.markdown }
}
$('download').onclick = async()=>{
  const [name,value] = output()
  if (name !== 'preview.zip') return download(name,value)
  try {
    download(name,await api('/download',previewPayload()))
  } catch (error) { toast(error.message) }
}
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
    toast('规则已保存到用户库')
  } catch (error) { toast(error.message) }
  finally { document.querySelector('main').inert = document.querySelector('header').inert = false }
}
window.onbeforeunload = e=>{if (dirty) {e.preventDefault();e.returnValue = true}}
api('/config').then(config=>{
  db = config
  switchRule(defaultRule())
}).catch(error=>diagnostics(error.message,true))
