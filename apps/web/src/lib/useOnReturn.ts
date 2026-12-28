import { useEffect, useEffectEvent } from "react";

// Runs when the page comes back into view or, while in view, back online: a phone is often
// offline for a moment after it is unlocked. A page can stay open overnight, and on a new day
// what it shows as today is over.
export function useOnReturn(onReturn: (isNewDay: boolean) => void) {
  const handleReturn = useEffectEvent(onReturn);

  useEffect(() => {
    let lastDate = new Date().toDateString();
    const handleChange = () => {
      if (document.visibilityState !== "visible") return;
      const date = new Date().toDateString();
      handleReturn(date !== lastDate);
      lastDate = date;
    };
    document.addEventListener("visibilitychange", handleChange);
    window.addEventListener("online", handleChange);
    return () => {
      document.removeEventListener("visibilitychange", handleChange);
      window.removeEventListener("online", handleChange);
    };
  }, []);
}
