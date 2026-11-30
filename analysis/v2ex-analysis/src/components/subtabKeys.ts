export function navigateSubtabs(event: KeyboardEvent) {
  const tabs = [...(event.currentTarget as HTMLElement).querySelectorAll<HTMLButtonElement>("[role=tab]")]
  const index = tabs.indexOf(event.target as HTMLButtonElement)
  if (index < 0) return
  let next: number
  switch (event.key) {
    case "ArrowLeft": next = (index + tabs.length - 1) % tabs.length; break
    case "ArrowRight": next = (index + 1) % tabs.length; break
    case "Home": next = 0; break
    case "End": next = tabs.length - 1; break
    default: return
  }
  event.preventDefault()
  tabs[next].focus()
  tabs[next].click()
}
