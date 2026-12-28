export function MealIcon({ className = "size-5" }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className={className} fill="none">
      <path
        d="M7 4.5v5a2 2 0 0 0 4 0v-5M9 4.5v15M16.5 13.5h-2c0-5 .6-8 2-9v15"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.6"
      />
    </svg>
  );
}
