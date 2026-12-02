import { useEffect, useState } from "react"

/** Tracks the `dark` class on <html>, so inline-styled components
 *  (like ReactBits' ShinyText) can pick a colour that reads in both themes. */
export function useIsDark() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"))
  useEffect(() => {
    const el = document.documentElement
    const obs = new MutationObserver(() => setDark(el.classList.contains("dark")))
    obs.observe(el, { attributes: true, attributeFilter: ["class"] })
    return () => obs.disconnect()
  }, [])
  return dark
}
