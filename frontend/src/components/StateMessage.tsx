import type { ReactNode } from "react";

export function Loading({ what = "data" }: { what?: string }) {
  return <p role="status" className="state">Loading {what}…</p>;
}

export function ErrorMessage({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="state error">
      <p>{error}</p>
      {onRetry && <button onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <div className="state empty">{children}</div>;
}
