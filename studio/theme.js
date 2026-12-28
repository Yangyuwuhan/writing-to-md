// Apply the saved preference before rendering the page content. CSS follows the OS.
;(() => {
  const key = 'writing-to-md.theme'
  const button = document.getElementById('wt-theme')
  const modes = ['system', 'dark', 'light']
  const names = {system:'跟随系统', dark:'深色', light:'浅色'}
  let next

  function apply(value) {
    const mode = modes.includes(value) ? value : 'system'
    document.documentElement.dataset.theme = mode
    next = modes[(modes.indexOf(mode) + 1) % modes.length]
    button.title = '主题 · ' + names[mode] + '，点击切换为' + names[next]
    button.setAttribute('aria-label', button.title)
  }

  function restore() {
    let saved
    try { saved = localStorage.getItem(key) } catch { /* Storage may be disabled. */ }
    apply(saved)
  }

  restore()
  button.addEventListener('click', () => {
    const choice = next
    apply(choice)
    try {
      if (choice === 'system') localStorage.removeItem(key)
      else localStorage.setItem(key, choice)
    } catch { /* Keep the selection for this page. */ }
  })
  window.addEventListener('storage', event => {
    if (event.key === key || event.key === null) restore()
  })
  window.addEventListener('pageshow', event => {
    if (event.persisted) restore()
  })
})()
