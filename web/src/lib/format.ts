export const rs = (n: number) =>
  "₹" + (n < 1 ? n.toFixed(2) : n.toLocaleString("en-IN", { maximumFractionDigits: 2 }))

export const kwh = (n: number) => (n < 0.01 ? n.toFixed(4) : n < 1 ? n.toFixed(3) : n.toFixed(2))

export const watts = (n: number) => (n >= 1000 ? (n / 1000).toFixed(2) + " kW" : Math.round(n) + " W")

export const clock = (ts: string) => (ts || "").slice(11, 16)

export const when = (ts: string) => {
  if (!ts) return "—"
  const d = ts.length <= 10 ? ts : ts.slice(5, 16).replace(" ", " · ")
  return d
}

export const dur = (h: number) =>
  h < 1 ? `${Math.round(h * 60)} min` : `${h.toFixed(1)} h`
