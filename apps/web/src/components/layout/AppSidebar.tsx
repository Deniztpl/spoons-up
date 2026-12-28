import type { ReactNode } from "react";
import { NavLink, useLocation } from "react-router";

import { AreaIcon } from "../../features/areas/components/AreaIcon";
import { MealIcon } from "../ui/MealIcon";
import { type Domain, domainOf } from "./domains";

type Page = { to: string; label: string; icon: ReactNode };

const navigation: Record<Domain, { name: string; pages: Page[] }> = {
  "goals-and-habits": {
    name: "Goals & Habits",
    pages: [
      { to: "/areas", label: "Areas", icon: <AreaIcon /> },
      { to: "/today", label: "Today", icon: <TodayIcon /> },
      { to: "/week", label: "Week", icon: <WeekIcon /> },
      { to: "/journal", label: "Journal", icon: <JournalIcon /> },
      { to: "/routines", label: "Routines", icon: <RoutinesIcon /> },
    ],
  },
  nutrition: {
    name: "Nutrition",
    pages: [{ to: "/nutrition", label: "Meals", icon: <MealIcon /> }],
  },
};

// The pages of the domain chosen in the header.
export function AppSidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { name, pages } = navigation[domainOf(useLocation().pathname)];

  return (
    <div className="flex h-full flex-col overflow-y-auto px-3 py-4">
      <div className="flex items-center gap-[9px] px-1.5 pb-5 pt-1">
        <span
          aria-hidden="true"
          className="grid size-[26px] place-items-center rounded-lg bg-accent text-xs font-semibold text-white"
        >
          S
        </span>
        <span className="text-[15px] font-semibold">Spoons Up</span>
      </div>

      <p className="px-1.5 pb-2 text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft">
        {name}
      </p>

      <nav aria-label={`${name} pages`} className="flex flex-col gap-0.5">
        {pages.map((page) => (
          <NavLink
            key={page.to}
            to={page.to}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-[9px] px-2.5 py-[9px] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                isActive
                  ? "bg-accent/12 font-semibold text-ink"
                  : "text-ink-soft hover:bg-card/70 hover:text-ink"
              }`
            }
            onClick={onNavigate}
          >
            {({ isActive }) => (
              <>
                <span
                  className={`grid w-5 place-items-center ${isActive ? "text-accent" : "text-ink-soft"}`}
                >
                  {page.icon}
                </span>
                {page.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <p className="mt-auto px-1.5 pt-8 text-[11px] text-muted-light">
        Small steps, gathered gently.
      </p>
    </div>
  );
}

function TodayIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none">
      <circle cx="12" cy="12" r="7.5" stroke="currentColor" strokeWidth="1.6" />
      <path
        d="m8.8 12.2 2.2 2.2 4.3-4.6"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.6"
      />
    </svg>
  );
}

function WeekIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none">
      <rect x="4.5" y="5.5" width="15" height="14" rx="2" stroke="currentColor" strokeWidth="1.6" />
      <path d="M8 3.8v3.4M16 3.8v3.4M4.8 9.5h14.4" stroke="currentColor" strokeLinecap="round" strokeWidth="1.6" />
      <path d="M8 13h2M13 13h2M8 16h2M13 16h2" stroke="currentColor" strokeLinecap="round" strokeWidth="1.4" />
    </svg>
  );
}

function RoutinesIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none">
      <path
        d="M6.5 15.5a5.5 5.5 0 0 1 11 0M4 15.5h16M12 4.5v2.2M5.6 8.2l1.5 1.5M18.4 8.2l-1.5 1.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.6"
      />
      <path d="M8 19h8" stroke="currentColor" strokeLinecap="round" strokeWidth="1.4" />
    </svg>
  );
}

function JournalIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none">
      <rect x="5.5" y="4.5" width="13" height="15" rx="2" stroke="currentColor" strokeWidth="1.6" />
      <path d="M9 4.8v14.4" stroke="currentColor" strokeWidth="1.6" />
      <path d="M12 9.5h3.5M12 13h3.5" stroke="currentColor" strokeLinecap="round" strokeWidth="1.4" />
    </svg>
  );
}
