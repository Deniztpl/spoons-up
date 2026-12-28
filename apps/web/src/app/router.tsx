import { Navigate, Route, Routes } from "react-router";

import { useAuth } from "../features/auth/hooks/useAuth";
import { AreasPage } from "../pages/AreasPage/AreasPage";
import { AuthPage } from "../pages/AuthPage/AuthPage";
import { JournalPage } from "../pages/JournalPage/JournalPage";
import { NutritionPage } from "../pages/NutritionPage/NutritionPage";
import { RoutinesPage } from "../pages/RoutinesPage/RoutinesPage";
import { TodayPage } from "../pages/TodayPage/TodayPage";
import { WeekPage } from "../pages/WeekPage/WeekPage";

export function AppRouter() {
  const { status, logout, retrySession } = useAuth();

  if (status === "checking") {
    return <SessionLoading />;
  }

  if (status === "unreachable") {
    return <SessionUnreachable onRetry={retrySession} />;
  }

  if (status === "authenticated") {
    return (
      <Routes>
        <Route path="/today" element={<TodayPage onLogout={logout} />} />
        <Route path="/week" element={<WeekPage onLogout={logout} />} />
        <Route path="/journal" element={<JournalPage onLogout={logout} />} />
        <Route path="/routines" element={<RoutinesPage onLogout={logout} />} />
        <Route path="/areas" element={<AreasPage onLogout={logout} />} />
        <Route path="/nutrition" element={<NutritionPage onLogout={logout} />} />
        <Route path="*" element={<Navigate to="/today" replace />} />
      </Routes>
    );
  }

  if (status === "unauthenticated") {
    return (
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return null;
}

function SessionLoading() {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-6 text-center">
      <div role="status" className="flex flex-col items-center gap-4 text-ink-soft">
        <span className="grid size-11 place-items-center rounded-2xl bg-accent text-sm font-bold text-white shadow-sm">
          S
        </span>
        <span className="text-sm font-medium">Restoring your session…</span>
      </div>
    </main>
  );
}

function SessionUnreachable({ onRetry }: { onRetry: () => void }) {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-6 text-center">
      <div className="flex max-w-xs flex-col items-center gap-4 text-ink-soft">
        <span className="grid size-11 place-items-center rounded-2xl bg-accent text-sm font-bold text-white shadow-sm">
          S
        </span>
        <p role="alert" className="text-sm font-medium">
          We couldn't reach Spoons Up. Check your connection and try again.
        </p>
        <button
          type="button"
          onClick={onRetry}
          className="rounded-xl bg-accent px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          Try again
        </button>
      </div>
    </main>
  );
}
