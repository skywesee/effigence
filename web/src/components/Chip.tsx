import { cn } from "@/lib/utils"

const TONES = {
  neutral: "bg-muted text-muted-foreground",
  green: "bg-emerald-500/12 text-emerald-700 dark:text-emerald-400",
  blue: "bg-blue-500/12 text-blue-700 dark:text-blue-400",
  violet: "bg-violet-500/12 text-violet-700 dark:text-violet-400",
  amber: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  rose: "bg-rose-500/12 text-rose-700 dark:text-rose-400",
} as const

export type ChipTone = keyof typeof TONES

/** Compact tag. Carries an icon so status is never colour-only. */
export function Chip({ icon: Icon, children, tone = "neutral", className }: {
  icon?: React.ElementType; children: React.ReactNode; tone?: ChipTone; className?: string
}) {
  return (
    <span className={cn(
      "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
      TONES[tone], className)}>
      {Icon && <Icon className="size-3 shrink-0" />}
      {children}
    </span>
  )
}

/** Chips describing the room right now — used across pages so they read the same. */
export function conditionChips(l: {
  temperature: number; humidity: number; light: number; motion: number
  relay?: string; light_on?: boolean
}) {
  return [
    { key: "temp", tone: (l.temperature < 16 ? "blue" : l.temperature > 28 ? "amber" : "green") as ChipTone,
      text: `${l.temperature.toFixed(1)}°C` },
    { key: "hum", tone: "blue" as ChipTone, text: `${Math.round(l.humidity)}% humidity` },
    { key: "light", tone: (l.light < 1500 ? "violet" : "amber") as ChipTone,
      text: l.light < 1500 ? "dark" : "bright" },
    { key: "occ", tone: (l.motion ? "green" : "neutral") as ChipTone,
      text: l.motion ? "occupied" : "empty" },
  ]
}
