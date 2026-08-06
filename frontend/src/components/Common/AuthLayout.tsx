import { Appearance } from "@/components/Common/Appearance"
import { CloakMark } from "@/components/Common/Logo"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-2">

      {/* ── Left: branded panel, always dark ───────────────────────────── */}
      <div className="relative hidden lg:flex lg:flex-col lg:items-center lg:justify-center bg-gradient-to-br from-zinc-950 via-zinc-900 to-zinc-800 overflow-hidden select-none">

        {/* Dot-grid texture */}
        <div
          className="absolute inset-0 pointer-events-none"
          style={{
            backgroundImage: "radial-gradient(circle, rgb(255 255 255 / 0.07) 1px, transparent 1px)",
            backgroundSize: "28px 28px",
          }}
        />

        {/* Ambient glow */}
        <div className="absolute top-1/4 -right-32 w-[28rem] h-[28rem] bg-blue-600/10 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute bottom-1/4 -left-32 w-[28rem] h-[28rem] bg-violet-600/8 rounded-full blur-3xl pointer-events-none" />

        {/* Hero lockup — native size, no transform hacks */}
        <div className="relative z-10 flex flex-col items-center gap-7 px-12 text-center">

          {/* Large display mark */}
          <div className="flex flex-col items-center gap-4">
            <CloakMark className="h-16 w-16 text-zinc-100" />
            <div className="flex flex-col items-center gap-1">
              <span className="text-4xl font-bold tracking-tight text-zinc-50 leading-none">
                CBAM
              </span>
              <span className="text-sm font-medium tracking-[0.2em] text-zinc-500 uppercase">
                CloakBrowser
              </span>
            </div>
          </div>

          {/* Divider */}
          <div className="flex items-center gap-2 w-48">
            <div className="h-px flex-1 bg-gradient-to-r from-transparent via-zinc-600 to-transparent" />
            <CloakMark className="h-3 w-3 text-zinc-600" />
            <div className="h-px flex-1 bg-gradient-to-r from-transparent via-zinc-600 to-transparent" />
          </div>

          {/* Tagline */}
          <p className="text-zinc-500 text-sm font-light tracking-[0.15em] uppercase">
            Manage your browser identities
          </p>

          {/* Accent bars */}
          <div className="flex gap-1.5 mt-2">
            <div className="h-0.5 w-8 rounded-full bg-blue-500/50" />
            <div className="h-0.5 w-4 rounded-full bg-violet-500/40" />
            <div className="h-0.5 w-2 rounded-full bg-purple-500/30" />
          </div>
        </div>
      </div>

      {/* ── Right: form panel ───────────────────────────────────────────── */}
      <div className="flex flex-col gap-4 p-6 md:p-10">
        <div className="flex justify-end">
          <Appearance />
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-xs">{children}</div>
        </div>
        <Footer />
      </div>

    </div>
  )
}
