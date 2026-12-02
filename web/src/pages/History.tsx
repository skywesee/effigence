import { useState } from "react"
import { AlertTriangle, ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react"
import { PageHeader, Section } from "@/components/layout/Page"
import { Chip } from "@/components/Chip"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { Empty } from "./Overview"
import { api } from "@/lib/api"
import { usePoll } from "@/hooks/usePoll"
import { rs, watts } from "@/lib/format"
import { toast } from "sonner"

const PAGE = 50

export default function History() {
  const [page, setPage] = useState(0)
  const [busy, setBusy] = useState(false)
  const [q, setQ] = useState("")
  const [only, setOnly] = useState<"all" | "used" | "flagged">("all")
  const { data, refresh } = usePoll(() => api.history(PAGE, page * PAGE), [page], 15000)

  const all = data?.rows ?? []
  const rows = all.filter(r => {
    if (only === "used" && !(r.kwh > 0)) return false
    if (only === "flagged" && !r.baseline_shift) return false
    if (q && !r.bucket.includes(q.trim())) return false
    return true
  })
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE))

  async function rebuild() {
    setBusy(true)
    try {
      const r = await api.rebuild()
      toast.success(`Rebuilt ${r.buckets} intervals from the raw log`)
      refresh()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Rebuild failed")
    } finally { setBusy(false) }
  }

  return (
    <div className="space-y-5">
      <PageHeader title="History"
        description={`Every 5-minute interval since the boards started reporting.`}>
        <Chip tone="neutral">{total.toLocaleString()} intervals</Chip>
        <Button variant="outline" size="sm" onClick={rebuild} disabled={busy}
          className="transition-transform active:scale-95">
          <RefreshCw className={busy ? "size-4 animate-spin" : "size-4"} />
          Rebuild
        </Button>
      </PageHeader>

      <Section title="Measured intervals"
        description="Energy is integrated from power; the zero point is the baseline used for that interval."
        dense
        actions={
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input value={q} onChange={e => setQ(e.target.value)} placeholder="Filter by date or time…"
                className="h-8 w-[180px] pl-8" aria-label="Filter intervals" />
            </div>
            <Select value={only} onValueChange={v => setOnly(v as typeof only)}>
              <SelectTrigger className="h-8 w-[130px]" aria-label="Show"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All intervals</SelectItem>
                <SelectItem value="used">Used energy</SelectItem>
                <SelectItem value="flagged">Re-zero only</SelectItem>
              </SelectContent>
            </Select>
          </>
        }>
          {!rows.length ? <Empty note={all.length ? "Nothing matches that filter." : "No history yet."} /> : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Interval</TableHead>
                    <TableHead className="text-right">kWh</TableHead>
                    <TableHead className="text-right">Cost</TableHead>
                    <TableHead className="text-right">Avg</TableHead>
                    <TableHead className="text-right">Peak</TableHead>
                    <TableHead className="text-right">Temp</TableHead>
                    <TableHead className="text-right">Occupied</TableHead>
                    <TableHead className="text-right">Zero pt</TableHead>
                    <TableHead></TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map(r => (
                    <TableRow key={r.bucket} className="transition-colors">
                      <TableCell className="font-mono text-xs whitespace-nowrap">{r.bucket.slice(5, 16)}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">{r.kwh.toFixed(5)}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">{rs(r.cost)}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">{watts(r.avg_w)}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">{watts(r.max_w)}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">
                        {r.avg_temp != null ? `${r.avg_temp.toFixed(1)}°` : "—"}
                      </TableCell>
                      <TableCell className="text-right font-mono tabular-nums">
                        {r.occupied_frac != null ? `${Math.round(r.occupied_frac * 100)}%` : "—"}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs tabular-nums text-muted-foreground">
                        {r.offset_a.toFixed(2)} A
                      </TableCell>
                      <TableCell>
                        {!!r.baseline_shift && (
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Badge variant="outline" className="gap-1 text-[10px] text-amber-600 dark:text-amber-400">
                                <AlertTriangle className="size-3" />re-zero
                              </Badge>
                            </TooltipTrigger>
                            <TooltipContent className="max-w-xs">
                              The current sensor's baseline moved during this interval, so energy here is
                              less reliable. Measured per-minute instead of across the whole interval.
                            </TooltipContent>
                          </Tooltip>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
      </Section>

      <div className="flex items-center justify-between">
        <p className="text-xs text-muted-foreground">
          Page {page + 1} of {pages}{rows.length !== all.length && ` · ${rows.length} of ${all.length} shown`}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={page === 0} onClick={() => setPage(p => p - 1)}>
            <ChevronLeft className="size-4" />Newer
          </Button>
          <Button variant="outline" size="sm" disabled={page + 1 >= pages} onClick={() => setPage(p => p + 1)}>
            Older<ChevronRight className="size-4" />
          </Button>
        </div>
      </div>
    </div>
  )
}
