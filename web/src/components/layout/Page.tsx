import { cn } from "@/lib/utils"

/**
 * Shared page scaffolding.
 *
 * Laws of UX applied here:
 *  - Proximity / Common Region: everything that belongs together sits in one
 *    Section with its own border and heading, separated by real whitespace.
 *  - Miller's Law: a page shows a few groups at a time, the rest behind tabs.
 *  - Hick's Law: controls live next to the ONE thing they affect, so you never
 *    scan the whole page to find out what a filter does.
 */

export function PageHeader({ title, description, children }: {
  title: string; description?: string; children?: React.ReactNode
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-muted-foreground">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

/** A labelled group. `actions` are the filters/controls scoped to THIS group. */
export function Section({ title, description, actions, children, className, dense }: {
  title?: string; description?: string; actions?: React.ReactNode
  children: React.ReactNode; className?: string; dense?: boolean
}) {
  return (
    <section className={cn("rounded-xl border bg-card", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
          <div className="min-w-0">
            {title && <h3 className="text-sm font-semibold leading-tight">{title}</h3>}
            {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={dense ? "" : "p-4"}>{children}</div>
    </section>
  )
}

/** A row of sections that read as one band. */
export function Group({ children, cols = 2, className }: {
  children: React.ReactNode; cols?: 1 | 2 | 3; className?: string
}) {
  return (
    <div className={cn("grid gap-4",
      cols === 1 ? "" : cols === 3 ? "lg:grid-cols-3" : "lg:grid-cols-2", className)}>
      {children}
    </div>
  )
}

/** Small labelled value — used inside groups so figures don't need a card each. */
export function Figure({ label, value, sub, tone }: {
  label: string; value: React.ReactNode; sub?: string; tone?: "default" | "muted"
}) {
  return (
    <div className="min-w-0">
      <p className="truncate text-xs text-muted-foreground">{label}</p>
      <p className={cn("font-mono text-lg font-semibold tabular-nums",
        tone === "muted" && "text-muted-foreground")}>{value}</p>
      {sub && <p className="truncate text-xs text-muted-foreground">{sub}</p>}
    </div>
  )
}
