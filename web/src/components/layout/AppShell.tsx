import { useEffect, useState } from "react"
import { NavLink, useLocation } from "react-router-dom"
import {
  BarChart3, Brain, Gauge, History, LayoutDashboard, Menu, Moon, Plug, Radio,
  FlaskConical, Leaf, MessageSquare, Settings as Cog, Sun, Thermometer, Zap,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { CommandPalette } from "@/components/CommandPalette"
import { Ago } from "@/components/LiveDot"
import { useLive } from "@/hooks/useLive"
import { cn } from "@/lib/utils"

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true, primary: true },
  { to: "/live", label: "Live", icon: Radio, primary: true },
  { to: "/comfort", label: "Comfort", icon: Thermometer, primary: true },
  { to: "/analytics", label: "Analytics", icon: BarChart3, primary: true },
  { to: "/eco", label: "Eco score", icon: Leaf },
  { to: "/assistant", label: "Assistant", icon: MessageSquare },
  { to: "/devices", label: "Devices", icon: Plug },
  { to: "/prediction", label: "Prediction", icon: Brain },
  { to: "/history", label: "History", icon: History },
  { to: "/settings", label: "Settings", icon: Cog },
]

function useTheme() {
  const [dark, setDark] = useState(() => {
    try { return localStorage.getItem("ef-theme") !== "light" } catch { return true }
  })
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark)
    try { localStorage.setItem("ef-theme", dark ? "dark" : "light") } catch { /* private mode */ }
  }, [dark])
  return { dark, toggle: () => setDark(d => !d) }
}

function NavItems({ onPick }: { onPick?: () => void }) {
  return (
    <>
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={onPick}
          className={({ isActive }) => cn(
            "group flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-all",
            "hover:translate-x-0.5 hover:bg-accent hover:text-accent-foreground",
            isActive ? "bg-accent text-accent-foreground" : "text-muted-foreground"
          )}>
          <Icon className="size-4 transition-transform group-hover:scale-110" />
          {label}
        </NavLink>
      ))}
    </>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { dark, toggle } = useTheme()
  const { tick, connected } = useLive()
  const live = tick?.live
  const loc = useLocation()
  const [sheet, setSheet] = useState(false)
  const demo = !!tick?.demo
  const title = NAV.find(n => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)))?.label ?? "Overview"

  const statusLine = live?.brain_online
    ? `${live.motion ? "occupied" : "empty"} · ${Math.round(live.watts)} W`
    : "brain.py offline"

  return (
    <div className="flex min-h-svh bg-background text-foreground">
      <aside className="hidden w-60 shrink-0 flex-col border-r bg-sidebar lg:flex">
        <div className="flex h-14 items-center gap-2 border-b px-4">
          <div className="grid size-7 place-items-center rounded-md bg-primary text-primary-foreground">
            <Zap className="size-4" />
          </div>
          <span className="font-semibold tracking-tight">effigence</span>
        </div>
        <nav className="flex flex-1 flex-col gap-1 p-3">
          <p className="px-3 pb-2 text-xs font-medium text-muted-foreground">Your energy</p>
          <NavItems />
        </nav>
        <div className="border-t p-3">
          <div className="flex items-center gap-2 text-xs">
            <span className={cn("size-2 shrink-0 rounded-full",
              live?.brain_online ? "animate-pulse bg-primary" : "bg-amber-500")} />
            <div className="min-w-0">
              <div className="truncate font-medium">{connected ? "ESP32 · streaming" : "ESP32 · live"}</div>
              <div className="truncate text-muted-foreground">{statusLine}</div>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-background/85 px-3 backdrop-blur md:px-6">
          <Sheet open={sheet} onOpenChange={setSheet}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                <Menu className="size-5" />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 p-0">
              <SheetHeader className="h-14 flex-row items-center gap-2 border-b px-4 space-y-0">
                <div className="grid size-7 place-items-center rounded-md bg-primary text-primary-foreground">
                  <Zap className="size-4" />
                </div>
                <SheetTitle className="text-base">effigence</SheetTitle>
              </SheetHeader>
              <nav className="flex flex-col gap-1 p-3"><NavItems onPick={() => setSheet(false)} /></nav>
            </SheetContent>
          </Sheet>

          <h1 className="shrink-0 text-sm font-semibold">{title}</h1>

          <div className="ml-auto flex items-center gap-2">
            <div className="hidden sm:block"><CommandPalette onToggleTheme={toggle} isDark={dark} /></div>
            {live && (
              <Badge variant="secondary" className="hidden gap-1.5 font-mono text-xs sm:inline-flex">
                <span className={cn("size-1.5 rounded-full", live.watts > 0 ? "bg-primary" : "bg-muted-foreground")} />
                {Math.round(live.watts)} W
              </Badge>
            )}
            {demo && (
              <Badge variant="secondary" className="gap-1.5 border-amber-500/40 text-amber-600 dark:text-amber-400">
                <FlaskConical className="size-3" />demo data
              </Badge>
            )}
            <Ago iso={live?.timestamp} className="hidden md:inline-flex" />
            <Button variant="ghost" size="icon" onClick={toggle} aria-label="Toggle theme"
              className="transition-transform active:scale-90">
              {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
            </Button>
          </div>
        </header>

        {/* mobile search row */}
        <div className="border-b p-3 sm:hidden">
          <CommandPalette onToggleTheme={toggle} isDark={dark} />
        </div>

        {demo && (
          <div className="flex items-center gap-2 border-b border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-700 dark:text-amber-300">
            <FlaskConical className="size-3.5 shrink-0" />
            <span>
              Demo data — this hosted copy generates its own readings. It is not a real home.
            </span>
          </div>
        )}

        <main className="flex-1 p-3 pb-24 md:p-6 lg:pb-6">
          <div className="mx-auto w-full max-w-6xl">{children}</div>
        </main>

        {/* mobile tab bar: 4 primary + More */}
        <nav className="fixed inset-x-0 bottom-0 z-30 flex border-t bg-background/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
          {NAV.filter(n => n.primary).map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => cn(
                "flex flex-1 flex-col items-center gap-1 py-2.5 text-[11px] transition-colors",
                isActive ? "text-primary" : "text-muted-foreground"
              )}>
              <Icon className="size-5" />{label}
            </NavLink>
          ))}
          <button onClick={() => setSheet(true)}
            className="flex flex-1 flex-col items-center gap-1 py-2.5 text-[11px] text-muted-foreground">
            <Gauge className="size-5" />More
          </button>
        </nav>
      </div>
    </div>
  )
}
