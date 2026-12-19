import type { ReactNode } from "react";

export type NoticeTone = "info" | "success" | "warning" | "danger";

export function Alert({
  tone = "info",
  title,
  children,
}: {
  tone?: NoticeTone;
  title: string;
  children?: ReactNode;
}): React.JSX.Element {
  const icons: Record<NoticeTone, string> = {
    info: "i",
    success: "✓",
    warning: "!",
    danger: "×",
  };
  return (
    <div className={`ui-alert ui-alert--${tone}`} role={tone === "danger" ? "alert" : "status"}>
      <span className="ui-alert__icon" aria-hidden="true">{icons[tone]}</span>
      <div>
        <strong>{title}</strong>
        {children ? <div className="ui-alert__body">{children}</div> : null}
      </div>
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }): React.JSX.Element {
  return (
    <div className="ui-loading" role="status" aria-live="polite" aria-label={label}>
      <span className="ui-spinner" aria-hidden="true" />
      <span>{label}…</span>
    </div>
  );
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}): React.JSX.Element {
  return (
    <div className="ui-empty">
      <strong>{title}</strong>
      {children ? <p>{children}</p> : null}
      {action}
    </div>
  );
}

export function Skeleton({ rows = 3 }: { rows?: number }): React.JSX.Element {
  return (
    <div className="ui-skeleton" role="status" aria-label="Loading content">
      {Array.from({ length: rows }, (_, index) => (
        <span key={index} className="ui-skeleton__row" />
      ))}
    </div>
  );
}
