import { Link } from "@tanstack/react-router"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

// Exported so AuthLayout can render the hero mark at display size
// without fighting Logo's internal layout constraints
export function CloakMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      className={className}
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      {/* Shield body — ghost fill */}
      <path
        d="M12 2.5L4.5 6V11.5C4.5 16.5 7.8 21.1 12 22.5C16.2 21.1 19.5 16.5 19.5 11.5V6L12 2.5Z"
        fill="currentColor"
        fillOpacity="0.12"
      />
      {/* Shield stroke */}
      <path
        d="M12 2.5L4.5 6V11.5C4.5 16.5 7.8 21.1 12 22.5C16.2 21.1 19.5 16.5 19.5 11.5V6L12 2.5Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      {/* Eye iris — horizontal almond */}
      <path
        d="M7.5 12C7.5 12 9 9 12 9C15 9 16.5 12 16.5 12C16.5 12 15 15 12 15C9 15 7.5 12 7.5 12Z"
        fill="currentColor"
        fillOpacity="0.25"
        stroke="currentColor"
        strokeWidth="1"
        strokeLinejoin="round"
      />
      {/* Pupil */}
      <circle cx="12" cy="12" r="2" fill="currentColor" fillOpacity="0.7" />
      {/* Glint */}
      <circle cx="12.8" cy="11.2" r="0.6" fill="currentColor" />
    </svg>
  )
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const content =
    variant === "icon" ? (
      <CloakMark className={cn("h-5 w-5 text-foreground", className)} />
    ) : variant === "responsive" ? (
      <>
        {/* Expanded: icon + wordmark */}
        <div className={cn(
          "flex items-center gap-2.5 group-data-[collapsible=icon]:hidden",
          className,
        )}>
          <CloakMark className="h-7 w-7 shrink-0 text-foreground" />
          <div className="flex flex-col leading-none">
            <span className="text-[15px] font-bold tracking-tight text-foreground">
              CBAM
            </span>
            <span className="text-[10px] text-muted-foreground mt-0.5 tracking-wide">
              CloakBrowser
            </span>
          </div>
        </div>
        {/* Collapsed: icon only */}
        <CloakMark className={cn(
          "h-5 w-5 text-foreground hidden group-data-[collapsible=icon]:block",
          className,
        )} />
      </>
    ) : (
      /* full variant */
      <div className={cn("flex items-center gap-2.5", className)}>
        <CloakMark className="h-7 w-7 shrink-0 text-foreground" />
        <div className="flex flex-col leading-none">
          <span className="text-[15px] font-bold tracking-tight text-foreground">
            CBAM
          </span>
          <span className="text-[10px] text-muted-foreground mt-0.5 tracking-wide">
            CloakBrowser
          </span>
        </div>
      </div>
    )

  if (!asLink) return content

  return (
    <Link to="/" className="inline-flex focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-sm">
      {content}
    </Link>
  )
}
