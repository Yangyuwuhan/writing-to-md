const message = document.getElementById('message')
for (const button of document.querySelectorAll('button[data-target]')) {
  button.addEventListener('click', async () => {
    button.disabled = true
    message.textContent = ''
    try {
      const response = await fetch('launch', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({target:button.dataset.target})
      })
      const result = await response.json()
      if (!response.ok) throw Error(result.error)
      message.textContent = '已请求系统' + button.textContent.trim()
    } catch (error) {
      message.textContent = error.message
    } finally {
      button.disabled = false
    }
  })
}
