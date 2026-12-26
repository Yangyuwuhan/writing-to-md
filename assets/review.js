// Commands are enabled only in an interactive, loopback review session.
const statusLine = document.querySelector("#message")
let editing = null
let busy = false

// Each decision reloads a new revision. Keep other edits from being lost.
function updateControls() {
  for (const field of document.querySelectorAll("textarea")) {
    field.readOnly = busy || (editing !== null && field !== editing)
  }
  for (const button of document.querySelectorAll("button[data-action]")) {
    const current = editing && button.closest(".question") === editing.closest(".question")
    const action = button.dataset.action
    if (action === "undo") button.hidden = !current
    button.disabled = busy || (editing !== null && !(current && ["correct", "undo"].includes(action)))
  }
}
document.addEventListener("input", event => {
  const field = event.target
  if (!field.matches("textarea")) return
  editing = field.value === field.defaultValue ? null : field
  statusLine.textContent = editing ? "请先保存或撤销这处改字。" : ""
  updateControls()
})
window.addEventListener("beforeunload", event => {
  if (editing) {
    event.preventDefault()
    event.returnValue = true
  }
})
document.addEventListener("click", async event => {
  const button = event.target.closest("button[data-action]")
  if (!button || button.disabled) return
  const page = button.closest("section")
  const card = button.closest(".question")
  const action = button.dataset.action
  if (action === "undo") {
    editing.value = editing.defaultValue
    editing.dispatchEvent(new Event("input", {bubbles:true}))
    return
  }
  const body = {action}
  if (page) Object.assign(body, {page: Number(page.dataset.page), version: page.dataset.version})
  if (card) {
    body.question = Number(card.dataset.index)
    if (action === "correct") body.value = card.querySelector("textarea").value
  }
  statusLine.textContent = "处理中…"
  busy = true
  updateControls()
  try {
    const response = await fetch("action", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)})
    const result = await response.json()
    if (!response.ok) throw Error(result.error)
    if (action === "open") {
      statusLine.textContent = "已请求系统打开 " + result.file
      return
    }
    if (action === "confirm") {
      button.textContent = "本页已核对"
      button.removeAttribute("data-action")
      page.classList.add("checked")
      statusLine.textContent = "已登记第 " + body.page + " 页"
      return
    }
    editing = null
    sessionStorage.setItem("reviewNotice", "已保存第 " + body.page + " 页的新版本，请重新核对本页。")
    location.hash = page.id
    location.reload()
  } catch (error) {
    statusLine.textContent = error.message
  } finally {
    busy = false
    updateControls()
  }
})
statusLine.textContent = sessionStorage.getItem("reviewNotice") || ""
sessionStorage.removeItem("reviewNotice")
