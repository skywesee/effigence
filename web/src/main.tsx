import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "./index.css"
import App from "./App.tsx"

try {
  if (localStorage.getItem("ef-theme") !== "light") document.documentElement.classList.add("dark")
} catch { /* private mode: fall back to light */ }

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>)
