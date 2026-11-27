// Shared menu dismissal; the caller owns menu state and its DOM boundary.
export function listenForMenuDismiss({outside,escape}) {
  const onOutside = event => outside(event)
  const onKey = event => { if (event.key === 'Escape') escape(event) }
  const events = ['pointerdown','click','contextmenu']
  for (const name of events) document.addEventListener(name,onOutside,true)
  document.addEventListener('keydown',onKey,true)
  return () => {
    for (const name of events) document.removeEventListener(name,onOutside,true)
    document.removeEventListener('keydown',onKey,true)
  }
}
