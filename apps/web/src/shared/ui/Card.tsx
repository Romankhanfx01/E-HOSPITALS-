import type { ReactNode } from "react";

export function Card({
  title,
  eyebrow,
  children,
  className = "",
  action,
}: {
  title?: string;
  eyebrow?: string;
  children: ReactNode;
  className?: string;
  action?: ReactNode;
}): React.JSX.Element {
  return (
    <section className={`ui-card ${className}`.trim()}>
      {(title || action) && (
        <header className="ui-card__header">
          <div>
            {eyebrow ? <p className="ui-card__eyebrow">{eyebrow}</p> : null}
            {title ? <h2 className="ui-card__title">{title}</h2> : null}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}
