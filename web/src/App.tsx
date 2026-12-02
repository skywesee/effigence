import { BrowserRouter, Route, Routes } from "react-router-dom"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import ClickSpark from "@/components/ClickSpark"
import { AppShell } from "@/components/layout/AppShell"
import Overview from "@/pages/Overview"
import Analytics from "@/pages/Analytics"
import Prediction from "@/pages/Prediction"
import Live from "@/pages/Live"
import Comfort from "@/pages/Comfort"
import Assistant from "@/pages/Assistant"
import Eco from "@/pages/Eco"
import History from "@/pages/History"
import Devices from "@/pages/Devices"
import Settings from "@/pages/Settings"

export default function App() {
  return (
    <BrowserRouter>
      <TooltipProvider delayDuration={200}>
      <ClickSpark sparkColor="#10b981" sparkCount={8} sparkRadius={14} duration={420}>
        <AppShell>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/live" element={<Live />} />
            <Route path="/comfort" element={<Comfort />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/eco" element={<Eco />} />
            <Route path="/prediction" element={<Prediction />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/history" element={<History />} />
            <Route path="/devices" element={<Devices />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Overview />} />
          </Routes>
        </AppShell>
        <Toaster richColors position="bottom-center" />
      </ClickSpark>
    </TooltipProvider>
    </BrowserRouter>
  )
}
