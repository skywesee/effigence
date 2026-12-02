import { useEffect, useRef, useState } from "react"
import { Bot, Send, Sparkles, User } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { PageHeader, Section } from "@/components/layout/Page"
import { Chip } from "@/components/Chip"
import { api, type AssistantReply } from "@/lib/api"
import { cn } from "@/lib/utils"

interface Msg { who: "you" | "bot"; text: string; intent?: string; understood?: boolean }

export default function Assistant() {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [prompts, setPrompts] = useState<{ id: string; q: string }[]>([])
  const [q, setQ] = useState("")
  const [busy, setBusy] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  // open with a real summary rather than an empty box
  useEffect(() => {
    api.askIntent("summary")
      .then((r: AssistantReply) => {
        setPrompts(r.prompts)
        setMsgs([{ who: "bot", text: r.reply, intent: r.intent, understood: true }])
      })
      .catch(() => setMsgs([{ who: "bot", text: "I can't reach the sensors right now.", understood: false }]))
  }, [])

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }) }, [msgs])

  async function ask(text: string) {
    const t = text.trim()
    if (!t || busy) return
    setQ("")
    setMsgs(m => [...m, { who: "you", text: t }])
    setBusy(true)
    try {
      const r = await api.ask(t)
      setMsgs(m => [...m, { who: "bot", text: r.reply, intent: r.intent, understood: r.understood }])
    } catch {
      setMsgs(m => [...m, { who: "bot", text: "Something went wrong reaching the sensors.", understood: false }])
    } finally { setBusy(false) }
  }

  return (
    <div className="space-y-5">
      <PageHeader title="Assistant" description="Ask about your energy — answers come from your live readings.">
        <Chip icon={Sparkles} tone="violet">built from real numbers</Chip>
      </PageHeader>

      <Section title="Conversation" dense>
        <ScrollArea className="h-[420px]">
          <div className="space-y-4 p-4">
            {!msgs.length && <Skeleton className="h-16" />}
            {msgs.map((m, i) => (
              <div key={i} className={cn("flex gap-2.5", m.who === "you" && "flex-row-reverse")}>
                <span className={cn("grid size-7 shrink-0 place-items-center rounded-full",
                  m.who === "bot" ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground")}>
                  {m.who === "bot" ? <Bot className="size-4" /> : <User className="size-4" />}
                </span>
                <div className={cn("max-w-[85%] space-y-1.5", m.who === "you" && "items-end text-right")}>
                  <div className={cn("rounded-xl px-3.5 py-2.5 text-sm",
                    m.who === "bot" ? "bg-muted/60" : "bg-primary text-primary-foreground")}>
                    {m.text}
                  </div>
                  {m.who === "bot" && m.intent && (
                    <div className="flex gap-1.5">
                      <Chip tone={m.understood ? "neutral" : "amber"}>
                        {m.understood ? m.intent : `best guess: ${m.intent}`}
                      </Chip>
                    </div>
                  )}
                </div>
              </div>
            ))}
            {busy && (
              <div className="flex gap-2.5">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-primary/10 text-primary">
                  <Bot className="size-4" />
                </span>
                <div className="flex items-center gap-1 rounded-xl bg-muted/60 px-3.5 py-3">
                  {[0, 1, 2].map(i => (
                    <span key={i} className="size-1.5 animate-bounce rounded-full bg-muted-foreground/60"
                      style={{ animationDelay: `${i * 120}ms` }} />
                  ))}
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>
        </ScrollArea>

        <div className="space-y-3 border-t p-4">
          <div className="flex flex-wrap gap-1.5">
            {prompts.map(p => (
              <button key={p.id} onClick={() => ask(p.q)} disabled={busy}
                className="rounded-full border px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50">
                {p.q}
              </button>
            ))}
          </div>
          <form className="flex gap-2" onSubmit={e => { e.preventDefault(); ask(q) }}>
            <Input value={q} onChange={e => setQ(e.target.value)} disabled={busy}
              placeholder="Ask about cost, comfort, what's on…" aria-label="Ask a question" />
            <Button type="submit" disabled={busy || !q.trim()}><Send className="size-4" />Ask</Button>
          </form>
          <p className="text-xs text-muted-foreground">
            This answers from templates filled with your live readings — it matches your question to a
            topic rather than understanding free text, so plain questions work best.
          </p>
        </div>
      </Section>
    </div>
  )
}
