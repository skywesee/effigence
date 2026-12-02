import { useEffect, useState } from "react"
import type { Live } from "@/lib/api"

export interface PredictionBlock {
  model: string; daily_kwh: number; daily_cost: number; daily_co2: number
  per_hour_kwh: number; per_hour_cost: number; monthly_kwh: number; monthly_cost: number
  decision: string; occupied: boolean; relay: string; light_on: boolean
  brain_online: boolean; updated: string
}
export interface LiveTick {
  live: Live; eco: number; message: string; prediction: PredictionBlock
  today: { kwh: number; cost: number; co2: number; peak_w: number; hours: number }
  tariff: number; demo?: boolean; ts: number
}

/* ---------------------------------------------------------------------------
   ONE shared stream for the whole app.

   Every component that wants live data subscribes to this single EventSource.
   Opening one per component would burn through the browser's ~6 connections
   per origin (an SSE stream holds its connection open), starving ordinary
   fetches and making the page look frozen.
--------------------------------------------------------------------------- */
type Listener = (s: { tick: LiveTick | null; connected: boolean }) => void

const subs = new Set<Listener>()
let state: { tick: LiveTick | null; connected: boolean } = { tick: null, connected: false }
let es: EventSource | null = null
let pollId: number | null = null

function emit(next: Partial<typeof state>) {
  state = { ...state, ...next }
  subs.forEach(fn => fn(state))
}

function startPolling() {
  if (pollId != null) return
  const grab = async () => {
    try {
      const r = await fetch("/api/overview?period=today")
      if (!r.ok) return
      const o = await r.json()
      emit({
        tick: {
          live: o.live, eco: o.eco, message: o.message, prediction: o.prediction,
          today: { kwh: o.measured.kwh, cost: o.measured.cost, co2: o.measured.co2,
                   peak_w: o.measured.peak_w, hours: o.measured.hours },
          tariff: o.tariff, ts: Date.now() / 1000,
        },
      })
    } catch { /* keep the last good tick */ }
  }
  grab()
  pollId = window.setInterval(grab, 4000)
}
function stopPolling() {
  if (pollId != null) { clearInterval(pollId); pollId = null }
}

function connect() {
  if (es) return
  try {
    es = new EventSource("/api/stream")
    es.addEventListener("tick", e => {
      try { emit({ tick: JSON.parse((e as MessageEvent).data), connected: true }); stopPolling() }
      catch { /* malformed frame; the next one will do */ }
    })
    es.onopen = () => { emit({ connected: true }); stopPolling() }
    es.onerror = () => { emit({ connected: false }); startPolling() }  // EventSource retries itself
  } catch {
    startPolling()
  }
}

export function useLive() {
  const [s, setS] = useState(state)
  useEffect(() => {
    subs.add(setS)
    connect()
    setS(state)
    return () => { subs.delete(setS) }   // keep the stream open: other views share it
  }, [])
  return s
}
