import { useCallback, useEffect, useRef, useState } from "react"

/** Fetch on mount + on an interval, without flashing a spinner on every tick. */
export function usePoll<T>(fn: () => Promise<T>, deps: unknown[] = [], ms = 5000) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const fnRef = useRef(fn)
  fnRef.current = fn

  const run = useCallback(async () => {
    try { setData(await fnRef.current()); setError(null) }
    catch (e) { setError(e instanceof Error ? e.message : String(e)) }
    finally { setLoading(false) }
  }, [])

  useEffect(() => {
    setLoading(true)
    run()
    if (!ms) return
    const id = setInterval(run, ms)
    return () => clearInterval(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, ms])

  return { data, error, loading, refresh: run }
}
