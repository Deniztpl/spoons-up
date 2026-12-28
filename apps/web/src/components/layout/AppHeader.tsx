import type { RefObject } from "react";
import { useLocation, useNavigate } from "react-router";

import { type Domain, domainHome, domainOf } from "./domains";

type AppHeaderProps = {
  menuButtonRef: RefObject<HTMLButtonElement | null>;
  isNavigationOpen: boolean;
  isLoggingOut: boolean;
  logoutErrorId?: string;
  onOpenNavigation: () => void;
  onOpenNotifications: () => void;
  onLogout: () => void;
};

function MenuIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none">
      <path
        d="M4 7h16M4 12h16M4 17h16"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </svg>
  );
}

function BellIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-[18px]" fill="none">
      <path
        d="M6 10a6 6 0 0 1 12 0c0 4.4 1.6 5.9 2 6.5H4c.4-.6 2-2.1 2-6.5ZM9.8 19.5a2.4 2.4 0 0 0 4.4 0"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.7"
      />
    </svg>
  );
}

export function AppHeader({
  menuButtonRef,
  isNavigationOpen,
  isLoggingOut,
  logoutErrorId,
  onOpenNavigation,
  onOpenNotifications,
  onLogout,
}: AppHeaderProps) {
  const { pathname } = useLocation();
  const navigate = useNavigate();

  return (
    <header className="relative z-30 flex h-14 shrink-0 items-center gap-3 border-b border-line px-4 sm:px-6 lg:px-[34px]">
      <button
        ref={menuButtonRef}
        type="button"
        aria-label="Open navigation menu"
        aria-controls="navigation-drawer"
        aria-expanded={isNavigationOpen}
        className="grid size-9 place-items-center rounded-[9px] border border-ink/14 bg-card text-ink-soft transition hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent lg:hidden"
        onClick={onOpenNavigation}
      >
        <MenuIcon />
      </button>

      <span
        aria-hidden="true"
        className="hidden size-[26px] place-items-center rounded-lg bg-accent text-xs font-semibold text-white sm:grid lg:hidden"
      >
        S
      </span>

      <label className="min-w-0">
        <span className="sr-only">Domain</span>
        <select
          aria-label="Domain"
          value={domainOf(pathname)}
          className="w-[148px] max-w-full truncate rounded-[9px] border border-ink/14 bg-card px-3 py-2 text-[13px] font-medium text-ink outline-none transition focus:border-accent focus:ring-3 focus:ring-accent/15 sm:w-[190px]"
          onChange={(event) => void navigate(domainHome[event.target.value as Domain])}
        >
          <option value="goals-and-habits">Goals &amp; Habits</option>
          <option value="nutrition">Nutrition</option>
          <option value="fitness" disabled>
            Fitness — Coming soon
          </option>
        </select>
      </label>

      <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
        <button
          type="button"
          aria-label="Notifications"
          aria-haspopup="dialog"
          className="grid size-9 place-items-center rounded-[9px] border border-ink/14 bg-card text-ink-soft transition hover:border-ink/25 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          onClick={onOpenNotifications}
        >
          <BellIcon />
        </button>
        <button
          type="button"
          disabled={isLoggingOut}
          aria-describedby={logoutErrorId}
          className="rounded-[9px] border border-ink/14 bg-card px-3.5 py-2 text-[13px] font-medium text-ink-soft transition hover:border-ink/25 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60"
          onClick={onLogout}
        >
          {isLoggingOut ? "Logging out…" : "Log out"}
        </button>
      </div>
    </header>
  );
}
