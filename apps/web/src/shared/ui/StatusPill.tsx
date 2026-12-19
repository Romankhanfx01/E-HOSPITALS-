import type { ReactNode } from "react";

export function StatusPill({
  tone = "info",
  children,
}: {
  tone?: "info" | "success" | "warning" | "danger" | "neutral";
  children: ReactNode;
}): React.JSX.Element {
  return (
    <span className={`ui-pill ui-pill--${tone}`}>
      <span aria-hidden="true">●</span> {children}
    </span>
  );
}
