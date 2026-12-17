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
const readers = {basic: '通用 · 兼容优先', math: '数学 · 支持表内公式', enhanced: '增强 · 支持公式着色与提示框'}
const colors = {block: '默认着色', markers: '仅保留颜色标记', full: '公式单独着色', none: '不保留颜色标记'}
const tables = {auto: '自动选择', pipe: '管道表', mermaid: '流程图 · Mermaid', grid: '横竖线式 · 分布律', html: '复杂表 · 合并单元格', image: '保留原图', array: '数学数组', linear: '按行展开'}
const basics = {'$settings':'基础排版', '$color':'颜色', '$table':'表格'}
const tableTips = {
  auto: '按内容选格式。明确的流程图、数学数组、HTML 和坐标保留原有结构。',
  pipe: '用 | 分隔列，空格在成稿中补 -。支持直接粘贴管道表。',
  mermaid: '用 flowchart TD 和箭头记录真实流程。普通行列数据无法推断箭头。',
  grid: '适合分布律。用 | 分列、换行分行，或直接写 LaTeX array。',
  html: '用 HTML 的 rowspan 和 colspan 合并格。部分阅读器无法渲染表内公式。',
  image: '用原页千分比坐标 [左,上,右,下] 裁图。仅有文字时不会推测坐标。',
  array: '全部格子都是行内公式时生成数学数组。',
  linear: '按列名逐行展开，适合小屏幕。'
}
const reservedKeys = new Set(['reader', 'color', 'table', 'font', 'level', 'constructor', 'prototype'])
const initialTemplate = '{{label}}\n\n{{body}}'
const storageKey = 'wtm.studio.v2'
const baseKey = '$settings'

function markedBlock(key, label, body) {
  const tag = label ? key + ' ' + label : key
  return '<!-- wtm:' + tag + ' -->\n' + body + '\n<!-- /wtm:' + key + ' -->'
}

const academicSample = [
  '# 导数与微分',
  markedBlock('question', '例 03 · 由定义求导', "设 $f(x)=x^2$，求 $f'(x)$。"),
  markedBlock('solution', '解', String.raw`由导数定义，

$$
\begin{aligned}
f'(x) &= \lim_{h\to 0}\frac{(x+h)^2-x^2}{h}\\
      &= \lim_{h\to 0}(2x+h) = 2x
\end{aligned}
$$`),
  markedBlock('note', '注意', '<!-- ink:red -->约去因子<!-- /ink -->之前，先确认 $h\\ne 0$。'),
  markedBlock('summary', '小结', "幂函数的求导公式为 $(x^n)'=nx^{n-1}$。")
].join('\n\n')

const scenes = {
  academic: {title: '学术 · 导数与微分', heading: '导数与微分', keys: ['question', 'solution', 'note', 'summary'], source: academicSample},
  office: {title: '办公 · 周会记录', heading: '编辑组周会记录', keys: ['meeting', 'agenda', 'speaker']},
  diary: {title: '日记 · 周末散步', heading: '周末散步', keys: ['date', 'journal', 'reflection']},
  miscellany: {title: '杂记 · 阅读札记', heading: '阅读札记', keys: ['excerpt', 'idea', 'annotation']},
  notebook: {title: '记事本 · 今日待办', heading: '今日待办', keys: ['memo', 'checklist', 'note']}
}
const specialExamples = {
  table: {
    title: '表格 · 分布与数字特征',
    source: String.raw`# 分布与数字特征

<!-- wtm:table 表 1 · 常见分布 -->
类型 | 分布 | 期望 | 方差
离散 | 二项分布 | $np$ | $np(1-p)$
^ | 泊松分布 | $\lambda$ | $\lambda$
连续 | 正态分布 | $\mu$ | $\sigma^2$
<!-- /wtm:table -->

<!-- wtm:table 表 2 · 分布律 -->
$X$ | $0$ | $1$ | $2$
$P$ | $\frac14$ | $\frac12$ | $\frac14$
<!-- /wtm:table -->`
  },
  color: {
    title: '颜色 · 彩笔与公式',
    source: String.raw`# 二项式展开

<!-- ink:blue -->完全平方公式<!-- /ink -->

<!-- ink:red -->注意中间项 $2ab$ 的符号。<!-- /ink -->

<!-- ink:green -->$$(a+b)^2=a^2+2ab+b^2$$<!-- /ink -->`
  }
}
const sceneByPreset = {学术: 'academic', 办公: 'office', 日记: 'diary', 杂记: 'miscellany', 记事本: 'notebook'}
const icons = {base: '≡', question: '？', solution: '∴', annotation: '❞', note: '!', supplement: '+', summary: '≔', figure: '◈', table: '▦', color: '◉'}
const jsonExamples = {
  equation: {
    title: '示例 · 一元二次方程',
    blocks: [
      {question: '求 $x^2=4$ 的实数解。', label: '例 1'},
      {solution: String.raw`$x=\pm 2$`, ink: 'red'},
      {table: [['$x$', '$x^2$'], ['$2$', '$4$'], ['$-2$', '$4$']]}
    ]
  },
  pipe: {title:'表格 · 管道与空格', blocks:[{table:'项目|甲|乙\n数量|2|\n备注|【red:待核】|已核'}]},
  mermaid: {title:'表格 · Mermaid 流程图', blocks:[{table:'flowchart TD\nA[读取题目] --> B{条件充分}\nB -->|是| C[计算]\nB -->|否| D[补充条件]'}]},
  grid: {title:'表格 · 横竖线分布律', blocks:[{table:String.raw`\begin{array}{|c|c|c|}\hline X&0&1\\\hline P&\frac13&\frac23\\\hline\end{array}`}]},
  html: {title:'表格 · 合并单元格', blocks:[{table:'<table><tr><th rowspan="2">班级</th><th colspan="2">人数</th></tr><tr><th>甲</th><th>乙</th></tr><tr><td>一班</td><td>12</td><td>13</td></tr></table>'}]},
  image: {title:'表格 · 原图裁切', blocks:[{table:[100,200,920,640],label:'表 1'}]},
  defaults: {
    title: '示例 · 省略标签与恢复笔色',
    blocks: [
      {question: '求 $x^2=4$ 的实数解。', label: '例 1'},
      {solution: ['两边开方。', {text: '核对正负号。', ink: 'default'}, '所以【default:实数解】有两个。'], ink: 'red'},
      {solution: '也可分解因式。', label: '法二'},
      {solution: '代入检验。', label: ''}
    ]
  },
  blockInk: {
    title: '示例 · 整段同色',
    blocks: [
      {proof: String.raw`由 $a=b$，得 $a+c=b+c$；因此 $2a=2b$。`, label: '证', ink: 'red'},
      {text: '设答对题数为 $X$，则 $X=0$ 或 $X=1$。', ink: 'blue'}
    ]
  },
  localInk: {
    title: '示例 · 局部笔色',
    blocks: [
      String.raw`当 $b\mid a$ 时，称 $b$ 是 $a$ 的一个【red:因数】。`,
      {table: [['项目', '取值'], ['抽样', '有放回【red:（或大批量无放回）】']]},
      {math: '(a+b)^2=a^2+【blue:2ab】+b^2'}
    ]
  },
  derivative: {
    title: '示例 · 导数笔记',
    blocks: [
      {question: '设 $f(x)=x^2$，求 $f\'(x)$。', label: '例 2'},
      {solution: '$f\'(x)=2x$。', label: '解'},
      {note: '求导后可代入给定的 $x$ 值。', label: '注意', ink: 'blue'}
    ]
  }
}

let storageAvailable = true
function readStorage(key) {
  try {
    return JSON.parse(localStorage.getItem(key) ?? 'null')
  } catch {
    return null
  }
}

const storage = readStorage(storageKey) ?? {}
storage.library ??= {}
storage.workspaces ??= {}
// Cached profiles can predate the removal of the text-only mode.
for (const cache of [storage.library, ...Object.values(storage.workspaces).map(w => w?.drafts)]) {
  for (const rule of Object.values(cache ?? {})) {
    if (rule?.options?.color === 'text') rule.options.color = 'block'
  }
}

let config
let workspace
let profile
let selection
let current = baseKey
let currentSample
let sourceFormat = 'markdown'
let jsonEditSerial = 0
let view = 'preview'
let requestSerial = 0
let renderTimer
let renderController
let toastTimer
let rendered = ''
let hasRender = false
let dialogAction

function persist() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(storage))
  } catch {
    if (storageAvailable) toast('浏览器存储不可用，请导出规则保留修改。')
    storageAvailable = false
  }
}

function toast(message) {
  clearTimeout(toastTimer)
  $('toast').textContent = message
  $('toast').hidden = false
  toastTimer = setTimeout(() => { $('toast').hidden = true }, 6500)
}

function dialog(title, children, action, submit = '确认') {
  $('dialog-title').textContent = title
  $('dialog-content').replaceChildren(...children)
  $('dialog-error').hidden = true
  $('dialog-submit').disabled = false
  $('dialog-submit').textContent = submit
  dialogAction = action
  $('dialog').showModal()
}

function confirmAction(title, description, submit, action) {
  dialog(title, [element('p', description)], action, submit)
}

function fill(select, entries, selected) {
  select.replaceChildren()
  for (const [key, label, children] of entries) {
    if (children) {
      const group = document.createElement('optgroup')
      group.label = label
      for (const [id, title] of children) group.append(new Option(title, id))
      select.append(group)
    } else {
      select.append(new Option(label, key))
    }
  }
  select.value = selected
}

function field(label, control, help = '') {
  const item = element('div', '', 'field')
  const tag = element('label', label)
  tag.htmlFor = control.id
  item.append(tag, control)
  if (help) {
    const description = element('small', help)
    description.id = control.id + '-help'
    control.setAttribute('aria-describedby', description.id)
    item.append(description)
  }
  return item
}

function textInput(id, value, {multiline = false, limit, hint = '', required = false} = {}) {
  const input = element(multiline ? 'textarea' : 'input')
  if (!multiline) input.type = 'text'
  input.id = id
  input.value = value
  input.spellcheck = false
  input.placeholder = hint
  input.required = required
  if (limit) input.maxLength = limit
  return input
}

function selectField(id, label, choices, value, action, help = '') {
  const control = element('select')
  control.id = id
  const entries = Array.isArray(choices) ? choices : Object.entries(choices)
  fill(control, entries, value)
  control.addEventListener('change', () => action(control.value))
  return field(label, control, help)
}

function currentModules() {
  return {...config.catalog, ...profile.modules}
}

function metadata(key) {
  const original = profile.modules[key] ?? config.catalog[key]
  return original ? {...original, ...profile.overrides[key]} : null
}

function labelFor(key) {
  return metadata(key)?.title || key
}

function ancestry(key) {
  const result = []
  const visited = new Set([key])
  let parent = metadata(key)?.parent
  while (parent && !visited.has(parent)) {
    result.push(parent)
    visited.add(parent)
    parent = metadata(parent)?.parent
  }
  return result
}

function enableModule(key) {
  profile.enabled = [...new Set([...profile.enabled, ...ancestry(key).reverse(), key])]
}

function changeEnabled(key) {
  if (profile.enabled.includes(key)) {
    profile.enabled = profile.enabled.filter(item => item !== key && !ancestry(item).includes(key))
  } else {
    enableModule(key)
  }
  drawNav()
  drawInspector()
  changed()
  $('nav').querySelector('[data-switch="' + CSS.escape(key) + '"]')?.focus()
}

function catalogExample(key) {
  const rule = metadata(key)
  if (!rule) return ''
  if (rule.example.includes('<!-- wtm:')) return rule.example
  return markedBlock(key, rule.title || key, rule.example)
}

function exampleSource(id) {
  const [type, key] = id.split(':')
  if (type === 'module') return catalogExample(key)
  if (type === 'special') return specialExamples[key].source
  const scene = scenes[key] ?? scenes.academic
  if (scene.source && scene.keys.every(item => own(currentModules(), item))) return scene.source
  return ['# ' + scene.heading, ...scene.keys.filter(item => metadata(item)).map(catalogExample)].join('\n\n')
}

function sampleEntries() {
  return [
    ['', '场景示例', Object.entries(scenes).map(([key, item]) => ['scene:' + key, item.title])],
    ['', '排版示例', Object.entries(specialExamples).map(([key, item]) => ['special:' + key, item.title])],
    ['', '模块示例', Object.keys(currentModules()).map(key => ['module:' + key, labelFor(key)])]
  ]
}

function refreshSampleOptions() {
  fill($('sample'), sampleEntries(), currentSample)
}

function defaultSample() {
  const name = selection.startsWith('preset:') ? selection.slice(7) : profile.name
  return 'scene:' + (sceneByPreset[name] ?? 'academic')
}

function selectSample(id) {
  currentSample = id
  workspace.samples[selection] = id
  refreshSampleOptions()
  loadSource()
  persist()
  scheduleRender(0)
}

function loadSource() {
  $('source').value = workspace.sources[currentSample] ?? exampleSource(currentSample)
  $('restore-sample').disabled = !own(workspace.sources, currentSample)
}

function clearOutput() {
  for (const id of ['preview', 'live-preview', 'code']) $(id).replaceChildren()
  rendered = ''
  hasRender = false
  showDiagnostics([])
}

function setSourceFormat(format) {
  sourceFormat = format
  const editingJson = format === 'json'
  $('sample-control').hidden = editingJson
  $('markdown-editor').hidden = editingJson
  $('json-controls').hidden = !editingJson
  $('json-editor').hidden = !editingJson
  clearOutput()
  if (editingJson) setView('source')
  scheduleRender(0)
}

function setJsonSource(source) {
  $('json-source').value = source
  clearOutput()
  setView('source')
  scheduleRender(0)
}

async function openJsonPage() {
  const [file] = $('page-file').files
  $('page-file').value = ''
  if (!file) return
  const serial = ++jsonEditSerial
  try {
    const source = (await file.text()).replace(/^\uFEFF/, '')
    if (serial !== jsonEditSerial || sourceFormat !== 'json') return
    $('json-sample').value = 'draft'
    setJsonSource(source)
    $('json-source').focus()
  } catch (error) {
    if (serial === jsonEditSerial) toast('无法读取 JSON 页 · ' + error.message)
  }
}

function profileOptions() {
  const options = [['', '内置规则', Object.keys(config.presets).map(name => ['preset:' + name, name])]]
  if (config.profile) options.push(['project', '当前项目规则'])
  const local = Object.keys(storage.library).map(name => ['local:' + name, name])
  if (local.length) options.push(['', '本地规则', local])
  return options
}

function refreshProfiles() {
  fill($('profiles'), profileOptions(), selection)
  $('remove').hidden = !selection.startsWith('local:')
}

function profileBase(id) {
  if (id === 'project') return config.profile
  if (id.startsWith('local:')) return storage.library[id.slice(6)]
  return config.presets[id.slice(7)]
}

function loadProfile(id, replace = false) {
  const base = profileBase(id)
  if (!base) return
  selection = id
  profile = copy(replace ? base : (workspace.drafts[id] ?? base))
  profile.labels ??= {}
  profile.options.headingLevel ??= 2
  workspace.selection = id
  current = own(basics,current) || metadata(current) ? current : baseKey
  const sample = workspace.samples[id] ?? defaultSample()
  currentSample = sample.startsWith('module:') && !metadata(sample.slice(7)) ? defaultSample() : sample
  refreshProfiles()
  drawNav()
  drawInspector()
  selectSample(currentSample)
}

function changed() {
  workspace.drafts[selection] = copy(profile)
  persist()
  scheduleRender()
}

function selectRule(key) {
  current = key
  drawNav()
  drawInspector()
  if (!own(basics,key)) selectSample('module:' + key)
  else if (key !== baseKey && sourceFormat === 'markdown') selectSample('special:' + key.slice(1))
}

function drawNav() {
  const nav = $('nav')
  const scroll = nav.scrollTop
  const groups = new Map([['', Object.keys(basics)]])
  for (const key of Object.keys(currentModules())) {
    const {group} = metadata(key)
    if (!groups.has(group)) groups.set(group, [])
    groups.get(group).push(key)
  }
  nav.replaceChildren()
  for (const [group, keys] of groups) {
    const area = element('div', '', 'rule-group')
    if (group) area.append(element('h3', group))
    for (const key of keys) {
      const isBasic = own(basics,key)
      const title = isBasic ? basics[key] : labelFor(key)
      const row = element('div', '', 'rule-row' + (key === current ? ' selected' : ''))
      const select = button('', () => {
        selectRule(key)
        nav.querySelector('[data-rule="' + CSS.escape(key) + '"]')?.focus()
      }, 'rule-link')
      select.classList.remove('button')
      select.dataset.rule = key
      select.title = title
      if (key === current) select.setAttribute('aria-current', 'true')
      const icon = element('span', icons[key === baseKey ? 'base' : isBasic ? key.slice(1) : key] ?? '·', 'rule-icon')
      icon.setAttribute('aria-hidden', 'true')
      select.append(icon, element('span', title, 'rule-text'))
      row.append(select)
      if (!isBasic) {
        const toggle = button('', () => changeEnabled(key), 'rule-switch')
        toggle.classList.remove('button')
        toggle.dataset.switch = key
        toggle.setAttribute('role', 'switch')
        toggle.setAttribute('aria-label', '启用' + title)
        toggle.setAttribute('aria-checked', String(profile.enabled.includes(key)))
        toggle.title = (profile.enabled.includes(key) ? '停用 ' : '启用 ') + title
        toggle.append(element('i'))
        row.append(toggle)
      }
      area.append(row)
    }
    nav.append(area)
  }
  nav.scrollTop = scroll
  $('rule-count').textContent = profile.enabled.length + ' 已启用'
}

function optionChanged(key, value) {
  profile.options[key] = value
  changed()
}

function basicFields() {
  const font = element('input')
  font.id = 'font-size'
  font.type = 'range'
  font.min = '12'
  font.max = '24'
  font.value = profile.options.font
  const output = element('output', font.value + ' px')
  output.htmlFor = font.id
  const fontField = field('预览字号', font, '调整工作室中的阅读预览。')
  const head = element('div', '', 'field-head')
  head.append(fontField.firstChild, output)
  fontField.prepend(head)
  font.addEventListener('input', () => {
    output.value = font.value + ' px'
    optionChanged('font', Number(font.value))
    updatePreviewFont()
  })

  const levels = element('fieldset', '', 'field segment-field')
  const choices = element('div', '', 'field-segments')
  levels.append(element('legend', '模块标题级别'), choices)
  for (const level of [2, 3, 4]) {
    const input = element('input')
    input.type = 'radio'
    input.name = 'heading-level'
    input.id = 'level-' + level
    input.value = String(level)
    input.checked = level === profile.options.level
    input.addEventListener('change', () => optionChanged('level', level))
    const label = element('label', 'H' + level)
    label.htmlFor = input.id
    choices.append(input, label)
  }

  const optionField = (key, label, choices, help) => selectField(key, label, choices, profile.options[key], value => optionChanged(key, value), help)
  return [
    fontField,
    levels,
    selectField('heading-level', '原稿章节默认级别', {'2':'H2','3':'H3','4':'H4'},
      String(profile.options.headingLevel), value => optionChanged('headingLevel', Number(value)), '仅在 JSON 标题未指定 level 时使用。'),
    optionField('reader', '阅读器能力', readers, '按成稿使用的 Markdown 阅读器选择。'),
    button('恢复基础设置', () => {
      const defaults = profileBase(selection).options
      for (const key of ['font', 'level', 'reader']) profile.options[key] = defaults[key]
      profile.options.headingLevel = defaults.headingLevel ?? 2
      updatePreviewFont()
      drawInspector()
      changed()
    })
  ]
}

function updateMetadata(key, fields) {
  const custom = own(profile.modules, key)
  const records = custom ? profile.modules : profile.overrides
  records[key] = {...records[key], ...fields}
  if (!own(workspace.sources, currentSample)) loadSource()
  changed()
}

function moduleText(key, label, attr, value, options, help = '') {
  const control = textInput('module-' + attr, value, options)
  if (attr === 'example') control.classList.add('mono')
  control.addEventListener('input', () => updateMetadata(key, {[attr]: control.value}))
  if (attr === 'title' || attr === 'group') {
    control.addEventListener('change', () => {
      drawNav()
      refreshSampleOptions()
      $('title').textContent = labelFor(key)
      $('inspector-group').textContent = metadata(key).group
    })
  }
  return field(label, control, help)
}

function parentChoices(key) {
  const choices = Object.keys(currentModules())
    .filter(item => item !== key && !ancestry(item).includes(key))
    .map(item => [item, labelFor(item) + ' · ' + item])
  return [['', '无父模块'], ...choices]
}

function changeParent(key, parent) {
  if (!parent && profile.options[key] === 'inherit') profile.options[key] = 'plain'
  updateMetadata(key, {parent})
  if (profile.enabled.includes(key)) enableModule(key)
  drawNav()
  drawInspector()
  changed()
  $('module-parent').focus()
}

function deleteModule(key) {
  const rule = metadata(key)
  const children = Object.keys(currentModules()).filter(item => metadata(item).parent === key)
  const note = children.length ? ' 直属子模块会转到它的父模块。' : ''
  confirmAction('移除自定义模块', '从当前规则移除「' + rule.title + '」？' + note, '移除模块', () => {
    for (const child of children) {
      const all = own(profile.modules, child) ? profile.modules : profile.overrides
      all[child] = {...all[child], parent: rule.parent}
      if (!rule.parent && profile.options[child] === 'inherit') profile.options[child] = 'plain'
    }
    delete profile.modules[key]
    delete profile.options[key]
    delete profile.templates[key]
    delete profile.labels[key]
    profile.enabled = profile.enabled.filter(item => item !== key)
    current = baseKey
    drawNav()
    drawInspector()
    if (currentSample === 'module:' + key) selectSample(defaultSample())
    else refreshSampleOptions()
    changed()
    toast('已移除自定义模块')
  })
}

function ruleFields(key, rule) {
  const choices = rule.parent ? {inherit: '继承 · ' + labelFor(rule.parent), ...layouts} : layouts
  const layout = selectField('module-layout', '显示方式', choices, profile.options[key], value => {
    if (value === 'template') profile.templates[key] ??= initialTemplate
    optionChanged(key, value)
    drawInspector()
    $('module-layout').focus()
  })
  const state = element('p', '', 'module-state')
  const enabled = profile.enabled.includes(key)
  state.append(element('strong', enabled ? '已启用' : '未启用'), ' · ' + key)
  const fields = [state, layout]
  const setting = own(profile.labels, key) ? profile.labels[key] : {mode: 'source', value: ''}
  const modes = {source: '跟随原稿', default: '使用默认标签', fixed: '统一标签', hidden: '隐藏标签'}
  fields.push(selectField('label-mode', '标签策略', modes, setting.mode, mode => {
    profile.labels[key] = {mode, value: setting.value || rule.title}
    drawInspector()
    changed()
    $('label-mode').focus()
  }, '跟随原稿只显示显式标签。统一或隐藏会影响题号、人名等原始信息。'))
  if (['default', 'fixed'].includes(setting.mode)) {
    const input = textInput('default-label', setting.value, {limit: 160, required: true})
    input.addEventListener('input', () => {
      setting.value = input.value
      changed()
    })
    fields.push(field('默认标签', input, setting.mode === 'default'
      ? 'JSON 省略 label 时使用。原稿无标签可写 label: ""。'
      : '替换原标签。显式空字符串仍隐藏该处标签。'))
  }
  if (profile.options[key] === 'template') {
    const input = textInput('module-template', profile.templates[key], {multiline: true, limit: 5000})
    input.classList.add('mono')
    input.addEventListener('input', () => {
      profile.templates[key] = input.value
      changed()
    })
    fields.push(field('Markdown 模板', input, '分别使用一次 {{label}} 与 {{body}}。正文可以单独成段。'))
  }
  fields.push(
    selectField('module-parent', '父模块', parentChoices(key), rule.parent, parent => changeParent(key, parent), '启用子模块时会同时启用父模块。'),
    moduleText(key, '模块名称', 'title', rule.title, {limit: 160, required: true}),
    moduleText(key, '模块分组', 'group', rule.group, {limit: 160, required: true}),
    moduleText(key, '识别提示', 'cue', rule.cue, {limit: 500}, '说明原稿中哪些内容适用此模块。'),
    moduleText(key, '模块示例', 'example', rule.example, {multiline: true, limit: 20000}, '可输入正文，或输入带有 wtm 标记的一段源稿。')
  )
  const actions = element('div', '', 'module-actions')
  actions.append(button('恢复显示方式', () => {
    const original = profileBase(selection)
    if (original.labels && own(original.labels, key)) profile.labels[key] = copy(original.labels[key])
    else delete profile.labels[key]
    const mode = original.options[key] ?? (rule.parent ? 'inherit' : 'plain')
    profile.options[key] = mode === 'inherit' && !rule.parent ? 'plain' : mode
    if (original.templates[key]) profile.templates[key] = original.templates[key]
    else delete profile.templates[key]
    drawInspector()
    changed()
  }))
  if (own(profile.modules, key)) actions.append(button('移除模块', () => deleteModule(key), 'quiet danger'))
  return [...fields, actions]
}

function specialFields(key) {
  const color = key === 'color'
  const value = profile.options[key]
  const tips = {block:'按原笔色整段着色，部分阅读器可能不解析 span 内公式。', markers:'保留【red:原文】等可读标记，不生成着色样式。', full:'增强阅读器下使用独立的数学颜色指令。', none:'移除成稿里的颜色和标记，保留原始 JSON。'}
  const select = selectField(key, color ? '笔迹颜色' : '优先格式', color ? colors : tables, value, v => {
    optionChanged(key, v)
    drawInspector()
    $(key).focus()
  }, (color ? tips : tableTips)[value])
  const reset = button('恢复预设', () => {
    optionChanged(key, profileBase(selection).options[key])
    drawInspector()
  })
  return [select, element('p', color ? '切换到 JSON 页的「局部笔色」可对照效果。' : '可在 JSON 页选择相应表格示例。改变格式不会重写当前源稿。', 'module-state'), reset]
}

function drawInspector() {
  const rule = metadata(current)
  $('inspector-group').textContent = rule?.group ?? '全局设置'
  $('title').textContent = rule?.title ?? basics[current]
  $('intro').textContent = rule ? '设置识别提示与 Markdown 显示方式。' : '这些设置应用于整份转录稿。'
  $('panel').replaceChildren(...(rule ? ruleFields(current, rule) : current === baseKey ? basicFields() : specialFields(current.slice(1))))
}

function addRule() {
  const keyInput = textInput('new-key', '', {limit: 32, hint: 'exam', required: true})
  keyInput.pattern = '[a-z][a-z0-9_\\x2d]{0,31}'
  const nameInput = textInput('new-name', '', {limit: 160, hint: '考试重点', required: true})
  const parentField = selectField('new-parent', '父模块', parentChoices(''), own(config.catalog, 'annotation') ? 'annotation' : '', () => {})
  dialog('新建自定义模块', [
    field('英文标识', keyInput, '以小写字母开头，可使用数字、下划线和连字符。'),
    field('模块名称', nameInput),
    parentField
  ], () => {
    const key = keyInput.value.trim()
    const title = nameInput.value.trim()
    const parent = $('new-parent').value
    if (own(currentModules(), key) || reservedKeys.has(key)) throw Error('此标识已被占用。')
    if (!title || /<!--|-->/.test(title)) throw Error('请输入可用的模块名称。')
    profile.modules[key] = {title, parent, group: '自定义', cue: '', example: markedBlock(key, title, '在这里填写模块示例。')}
    profile.options[key] = parent ? 'inherit' : 'plain'
    enableModule(key)
    changed()
    selectRule(key)
    $('nav').querySelector('[aria-current="true"]')?.scrollIntoView({block: 'nearest'})
  }, '创建模块')
}

async function request(path, payload, signal) {
  const response = await fetch('/' + path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
    signal
  })
  const contentType = response.headers.get('Content-Type') ?? ''
  const data = contentType.includes('application/json') ? await response.json() : null
  if (!response.ok || !data) {
    const error = Error(data?.error ?? '本地工作室请求失败（' + response.status + '）')
    error.status = response.status
    throw error
  }
  return data
}

async function normalize(raw) {
  try {
    return (await request('profile', {profile: raw})).profile
  } catch (error) {
    if (error.status !== 404) throw error
    return (await request('render', {source: '', profile: raw})).profile
  }
}

function setRenderState(message, status = '') {
  $('render-state').textContent = message
  $('render-state').dataset.status = status
}

function showDiagnostics(messages, status = 'warning') {
  const visible = messages.length > 0
  const box = $('diagnostics')
  box.hidden = !visible
  box.dataset.status = status
  $('diagnostic-title').textContent = status === 'error' ? '渲染错误' : messages.length + ' 条排版提示'
  $('diagnostic-list').replaceChildren(...messages.map(message => element('li', message)))
  if (status === 'error') $('diagnostic-details').open = true
}

function updatePreviewFont() {
  $('sheet').style.setProperty('--preview-font', profile.options.font + 'px')
}

function markdownPreview(value) {
  const root = document.createDocumentFragment()
  if (!value.trim()) {
    root.append(element('p', '源稿为空。在「编辑源稿」中输入内容。', 'empty-document'))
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
    if (sourceFormat === 'markdown' && image.alt === '图 p1-1' && currentSample === 'module:figure') image.src = 'graph.svg'
    else image.replaceWith(element('em', '〔图片' + (image.alt ? ' · ' + image.alt : '') + '〕'))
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
  const copies = document.querySelectorAll('#preview pre > code.language-mermaid')
  for (const [i,node] of nodes.entries()) {
    const source = node.textContent.trim()
    if (!/^(flowchart|graph)\s+(TD|TB|BT|RL|LR)\b/i.test(source) || /%%\{|(?:^|;)\s*click\b/im.test(source)) throw Error('只支持静态流程图')
    for (const [j,target] of [node,copies[i]].entries()) {
      if (serial !== requestSerial) return
      const {svg} = await engine.render('chart'+serial+'x'+i+'x'+j,source)
      if (serial !== requestSerial) return
      const box = element('div','','table-wrap')
      box.innerHTML = svg
      target.parentElement.replaceWith(box)
    }
  }
}

function updateOutput(markdown) {
  const formatted = markdownPreview(markdown)
  $('preview').replaceChildren(formatted.cloneNode(true))
  $('live-preview').replaceChildren(formatted)
  $('code').textContent = markdown
  rendered = markdown
  hasRender = true
}

function allowMarkdownActions(enabled) {
  $('download').disabled = !enabled
  $('copy').disabled = !enabled
}

function scheduleRender(delay = 135) {
  clearTimeout(renderTimer)
  renderController?.abort()
  updatePreviewFont()
  allowMarkdownActions(false)
  const serial = ++requestSerial
  setRenderState('正在排版…')
  renderTimer = setTimeout(async () => {
    const controller = new AbortController()
    renderController = controller
    try {
      const payload = sourceFormat === 'json'
        ? {format: 'json', source: $('json-source').value, profile}
        : {source: $('source').value, profile}
      const result = await request('render', payload, controller.signal)
      if (serial !== requestSerial) return
      updateOutput(result.markdown)
      await renderCharts(serial)
      if (serial !== requestSerial) return
      showDiagnostics(result.warnings)
      setRenderState(result.warnings.length ? '预览已更新 · 有排版提示' : '预览已更新')
      allowMarkdownActions(true)
    } catch (error) {
      if (serial !== requestSerial || error.name === 'AbortError') return
      showDiagnostics([error.message], 'error')
      setRenderState(hasRender ? '显示上一次成功排版' : '等待修正排版错误', 'error')
      if (!hasRender) {
        const message = element('p', '修正上方错误后会自动刷新。', 'empty-document')
        $('preview').replaceChildren(message)
        $('live-preview').replaceChildren(message.cloneNode(true))
      }
    }
  }, delay)
}

function setView(key, focus = false) {
  view = key
  for (const tab of $('tabs').querySelectorAll('[role="tab"]')) {
    const selected = tab.dataset.view === key
    tab.setAttribute('aria-selected', String(selected))
    tab.tabIndex = selected ? 0 : -1
    $(tab.getAttribute('aria-controls')).hidden = !selected
    if (focus && selected) tab.focus()
  }
}

function toggleTheme(dark) {
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  $('theme').setAttribute('aria-pressed', String(dark))
  $('theme').title = dark ? '切换浅色模式' : '切换深色模式'
  $('theme-label').textContent = dark ? '浅色' : '深色'
}

function download(name, value, type = 'text/plain') {
  const link = element('a')
  link.href = URL.createObjectURL(new Blob([value], {type: type + ';charset=utf-8'}))
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1200)
}

function addLocal(name, value, sample = defaultSample()) {
  const id = 'local:' + name
  Object.defineProperty(storage.library, name, {value, writable: true, configurable: true, enumerable: true})
  workspace.samples[id] = sample
  delete workspace.drafts[id]
  loadProfile(id, true)
  persist()
}

function saveProfile() {
  const nameInput = textInput('local-name', profile.name, {limit: 160, required: true})
  const overwrite = element('input')
  overwrite.type = 'checkbox'
  overwrite.id = 'overwrite-local'
  const overwriteLabel = element('label')
  overwriteLabel.append(overwrite, ' 覆盖同名本地规则')
  dialog('另存本地规则', [field('规则名称', nameInput), overwriteLabel], async () => {
    const name = nameInput.value.trim()
    if (!name) throw Error('请输入规则名称。')
    if (own(storage.library, name) && !overwrite.checked) throw Error('已有同名规则。请更换名称或勾选覆盖。')
    const saved = await normalize({...profile, name})
    addLocal(name, saved, currentSample)
    toast('已保存到此浏览器')
  }, '保存规则')
}

async function importProfile() {
  const [file] = $('file').files
  $('file').value = ''
  if (!file) return
  try {
    const raw = JSON.parse((await file.text()).replace(/^\uFEFF/, ''))
    const value = await normalize(raw)
    let name = value.name
    let suffix = 2
    while (own(storage.library, name)) name = value.name + ' (' + suffix++ + ')'
    const sample = 'scene:' + (sceneByPreset[value.name] ?? 'academic')
    addLocal(name, value, sample)
    toast('已导入规则「' + name + '」')
  } catch (error) {
    toast('导入失败 · ' + error.message)
  }
}

function removeProfile() {
  const id = selection
  const name = selection.slice(6)
  confirmAction('删除本地规则', '从此浏览器删除「' + name + '」及对应的规则草稿？', '删除规则', () => {
    delete storage.library[name]
    for (const item of Object.values(storage.workspaces)) {
      delete item.samples[id]
      delete item.drafts[id]
    }
    loadProfile(config.profile ? 'project' : 'preset:学术')
    toast('已删除本地规则')
  })
}

function applyProfile() {
  const description = '将当前规则写入「' + config.project + '」的 style.json。重新组装项目后，成稿会使用新规则。'
  confirmAction('应用到项目', description, '写入 style.json', async () => {
    const result = await request('apply', {source: '', profile})
    config.profile = result.profile
    delete workspace.drafts.project
    workspace.samples.project = currentSample
    loadProfile('project', true)
    toast('已应用到项目「' + config.project + '」')
  })
}

async function migrateLibrary() {
  if (storage.migrated) return
  const old = readStorage('wtm.v1') ?? {}
  for (const [name, value] of Object.entries(old)) {
    if (own(storage.library, name)) continue
    try {
      const migrated = await normalize({...value, name})
      Object.defineProperty(storage.library, name, {value: migrated, writable: true, configurable: true, enumerable: true})
    } catch (error) {
      if (!error.status || error.status !== 400) return
      toast('旧规则「' + name + '」暂无可用迁移，原始记录已保留。')
    }
  }
  storage.migrated = true
  persist()
}

async function initialize() {
  toggleTheme(storage.theme === 'dark')
  try {
    const response = await fetch('/config')
    if (!response.ok) throw Error('无法读取本地配置（' + response.status + '）')
    config = await response.json()
    if (!config.catalog || !config.presets?.学术) throw Error('此版本的配置接口需要更新。')
    const context = 'project:' + (config.workspace || config.project || 'unbound')
    workspace = storage.workspaces[context] ??= {samples: {}, sources: {}, drafts: {}}
    await migrateLibrary()
    const preferred = workspace.selection ?? ''
    const id = profileBase(preferred) ? preferred : (config.profile ? 'project' : 'preset:学术')
    loadProfile(id)
    $('status-text').textContent = config.project || '本地运行'
    $('status').title = config.project || '工作室在本地运行'
    $('apply').hidden = !config.project
    $('source-format').value = sourceFormat
    for (const key of ['profiles', 'sample', 'source', 'source-format', 'add', 'load', 'save', 'export', 'apply']) $(key).disabled = false
  } catch (error) {
    $('status-text').textContent = '连接失败'
    $('status').dataset.state = 'error'
    setRenderState('工作室启动失败', 'error')
    showDiagnostics([error.message], 'error')
  }
}

$('tabs').addEventListener('click', event => {
  const tab = event.target.closest('[data-view]')
  if (tab) setView(tab.dataset.view)
})
$('tabs').addEventListener('keydown', event => {
  const views = ['preview', 'source', 'code']
  const shortcuts = {ArrowLeft: -1, ArrowRight: 1, Home: 0, End: 2}
  if (!own(shortcuts, event.key)) return
  event.preventDefault()
  const index = event.key === 'Home' || event.key === 'End'
    ? shortcuts[event.key]
    : (views.indexOf(view) + shortcuts[event.key] + views.length) % views.length
  setView(views[index], true)
})
$('theme').addEventListener('click', () => {
  const dark = storage.theme !== 'dark'
  storage.theme = dark ? 'dark' : 'light'
  toggleTheme(dark)
  persist()
})
$('profiles').addEventListener('change', event => loadProfile(event.target.value))
$('sample').addEventListener('change', event => selectSample(event.target.value))
const jsonSample = $('json-sample')
const jsonSource = $('json-source')
fill(jsonSample, [['draft', '当前 JSON 草稿'], ...Object.entries(jsonExamples).map(([id, {title}]) => [id, title])], 'equation')
jsonSample.options[0].disabled = true
jsonSource.value = JSON.stringify(jsonExamples.equation.blocks, null, 2)
$('source-format').addEventListener('change', event => {
  jsonEditSerial++
  setSourceFormat(event.target.value)
})
jsonSample.addEventListener('change', () => {
  jsonEditSerial++
  setJsonSource(JSON.stringify(jsonExamples[jsonSample.value].blocks, null, 2))
})
jsonSource.addEventListener('input', () => {
  jsonEditSerial++
  jsonSample.value = 'draft'
  scheduleRender()
})
$('open-json').addEventListener('click', () => $('page-file').click())
$('page-file').addEventListener('change', openJsonPage)
$('source').addEventListener('input', () => {
  workspace.sources[currentSample] = $('source').value
  $('restore-sample').disabled = false
  persist()
  scheduleRender()
})
$('restore-sample').addEventListener('click', () => {
  confirmAction('恢复默认示例', '用原始示例替换当前示例的源稿草稿？', '恢复示例', () => {
    delete workspace.sources[currentSample]
    loadSource()
    persist()
    scheduleRender(0)
  })
})
$('add').addEventListener('click', addRule)
$('save').addEventListener('click', saveProfile)
$('load').addEventListener('click', () => $('file').click())
$('file').addEventListener('change', importProfile)
$('remove').addEventListener('click', removeProfile)
$('apply').addEventListener('click', applyProfile)
$('export').addEventListener('click', async () => {
  try {
    const normalized = await normalize(profile)
    download('style.json', JSON.stringify(normalized, null, 2) + '\n', 'application/json')
  } catch (error) {
    toast('导出失败 · ' + error.message)
  }
})
$('download').addEventListener('click', () => download('preview.md', rendered, 'text/markdown'))
$('copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(rendered)
    toast('已复制 Markdown')
  } catch {
    const range = document.createRange()
    range.selectNodeContents($('code'))
    const selection = window.getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
    toast('已选中 Markdown，可使用浏览器的复制命令。')
  }
})
$('dialog-cancel').addEventListener('click', () => $('dialog').close())
$('dialog').addEventListener('cancel', event => {
  if ($('dialog-submit').disabled) event.preventDefault()
})
$('dialog-form').addEventListener('submit', async event => {
  event.preventDefault()
  $('dialog-submit').disabled = true
  $('dialog-cancel').disabled = true
  $('dialog-error').hidden = true
  try {
    await dialogAction()
    $('dialog').close()
  } catch (error) {
    $('dialog-error').textContent = error.message
    $('dialog-error').hidden = false
  } finally {
    $('dialog-submit').disabled = false
    $('dialog-cancel').disabled = false
  }
})

initialize()
