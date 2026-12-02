import { cn } from "@/lib/utils"

/** CSS-only entrance animation (see .ef-reveal in index.css). */
export function Reveal({ children, delay = 0, className }: {
  children: React.ReactNode; delay?: number; className?: string
}) {
  return (
    <div className={cn("ef-reveal", className)} style={{ animationDelay: `${delay}ms` }}>
      {children}
    </div>
  )
}
