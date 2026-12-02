import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import {
  Activity, BarChart3, Brain, History, Plug, Radio, Settings as Cog, Search,
  DoorOpen, Lightbulb, Moon, Sun, RefreshCw, IndianRupee, Thermometer, Zap,
  Leaf, MessageSquare,
} from "lucide-react"
import {
  Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem,
  CommandList, CommandSeparator, CommandShortcut,
} from "@/components/ui/command"
import { api } from "@/lib/api"
import { toast } from "sonner"

const PAGES = [
  { to: "/", label: "Overview", icon: Activity, hint: "live summary, today's usage" },
  { to: "/live", label: "Live readings", icon: Radio, hint: "sensors, 1 Hz trace" },
  { to: "/comfort", label: "Comfort", icon: Thermometer, hint: "temperature band, light threshold, what it learned" },
  { to: "/prediction", label: "Prediction", icon: Brain, hint: "forecast, model inputs" },
  { to: "/eco", label: "Eco score", icon: Leaf, hint: "score, why, badges, trend" },
  { to: "/assistant", label: "Assistant", icon: MessageSquare, hint: "ask about your energy" },
  { to: "/analytics", label: "Analytics", icon: BarChart3, hint: "charts, by hour, by day" },
  { to: "/history", label: "History", icon: History, hint: "every measured interval" },
  { to: "/devices", label: "Devices", icon: Plug, hint: "rooms and devices" },
  { to: "/settings", label: "Settings", icon: Cog, hint: "tariff, home name" },
]

interface Entity { id: string; name: string; kind: "room" | "device"; sub?: string }

export function CommandPalette({ onToggleTheme, isDark }: { onToggleTheme: () => void; isDark: boolean }) {
  const [open, setOpen] = useState(false)
  const [entities, setEntities] = useState<Entity[]>([])
  const nav = useNavigate()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || e.key === "/") {
        const el = document.activeElement
        const typing = el instanceof HTMLElement &&
          (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)
        if (e.key === "/" && typing) return
        e.preventDefault()
        setOpen(o => !o)
      }
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [])

  // load rooms + devices so they're searchable too
  useEffect(() => {
    if (!open) return
    Promise.all([api.rooms(), api.devicesList()])
      .then(([rooms, devs]) => {
        const byRoom = new Map(rooms.map(r => [r.id, r.name]))
        setEntities([
          ...rooms.map(r => ({ id: r.id, name: r.name, kind: "room" as const })),
          ...devs.map(d => ({
            id: d.id, name: d.name, kind: "device" as const,
            sub: `${byRoom.get(d.room_id) ?? "Unassigned"} · ${d.watts} W`,
          })),
        ])
      })
      .catch(() => setEntities([]))
  }, [open])

  const go = (to: string) => { setOpen(false); nav(to) }

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="inline-flex h-9 w-full max-w-64 items-center gap-2 rounded-md border bg-muted/40 px-3 text-sm text-muted-foreground transition-colors hover:bg-muted"
        aria-label="Search the app">
        <Search className="size-4" />
        <span className="truncate">Search…</span>
        <kbd className="ml-auto hidden rounded border bg-background px-1.5 font-mono text-[10px] sm:inline">⌘K</kbd>
      </button>

      <CommandDialog open={open} onOpenChange={setOpen} title="Search" description="Jump anywhere">
        <Command>
        <CommandInput placeholder="Search pages, rooms, devices, actions…" />
        <CommandList>
          <CommandEmpty>Nothing matched.</CommandEmpty>

          <CommandGroup heading="Go to">
            {PAGES.map(p => (
              <CommandItem key={p.to} value={`${p.label} ${p.hint}`} onSelect={() => go(p.to)}>
                <p.icon className="size-4" />
                <span>{p.label}</span>
                <span className="ml-2 truncate text-xs text-muted-foreground">{p.hint}</span>
              </CommandItem>
            ))}
          </CommandGroup>

          {!!entities.length && (
            <>
              <CommandSeparator />
              <CommandGroup heading="Rooms & devices">
                {entities.map(e => (
                  <CommandItem key={e.kind + e.id} value={`${e.name} ${e.sub ?? ""} ${e.kind}`}
                    onSelect={() => go("/devices")}>
                    {e.kind === "room" ? <DoorOpen className="size-4" /> : <Lightbulb className="size-4" />}
                    <span>{e.name}</span>
                    {e.sub && <span className="ml-2 truncate text-xs text-muted-foreground">{e.sub}</span>}
                    <CommandShortcut>{e.kind}</CommandShortcut>
                  </CommandItem>
                ))}
              </CommandGroup>
            </>
          )}

          <CommandSeparator />
          <CommandGroup heading="Actions">
            <CommandItem value="theme dark light appearance" onSelect={() => { onToggleTheme(); setOpen(false) }}>
              {isDark ? <Sun className="size-4" /> : <Moon className="size-4" />}
              <span>Switch to {isDark ? "light" : "dark"} mode</span>
            </CommandItem>
            <CommandItem value="tariff price per unit cost settings" onSelect={() => go("/settings")}>
              <IndianRupee className="size-4" /><span>Change price per unit</span>
            </CommandItem>
            <CommandItem value="add device room new" onSelect={() => go("/devices")}>
              <Plug className="size-4" /><span>Add a room or device</span>
            </CommandItem>
            <CommandItem value="rebuild history recalculate energy"
              onSelect={async () => {
                setOpen(false)
                try { const r = await api.rebuild(); toast.success(`Rebuilt ${r.buckets} intervals`) }
                catch { toast.error("Rebuild failed") }
              }}>
              <RefreshCw className="size-4" /><span>Rebuild history from the raw log</span>
            </CommandItem>
            <CommandItem value="ask question assistant chat help" onSelect={() => go("/assistant")}>
              <MessageSquare className="size-4" /><span>Ask the assistant something</span>
            </CommandItem>
            <CommandItem value="eco score badges milestones green" onSelect={() => go("/eco")}>
              <Leaf className="size-4" /><span>Check my eco score</span>
            </CommandItem>
            <CommandItem value="comfort temperature light threshold warm cold" onSelect={() => go("/comfort")}>
              <Thermometer className="size-4" /><span>Adjust comfort settings</span>
            </CommandItem>
            <CommandItem value="live readings now watts power" onSelect={() => go("/live")}>
              <Zap className="size-4" /><span>Show live readings</span>
            </CommandItem>
          </CommandGroup>
        </CommandList>
        </Command>
      </CommandDialog>
    </>
  )
}
