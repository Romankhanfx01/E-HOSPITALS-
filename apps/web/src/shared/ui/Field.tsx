import { forwardRef, type InputHTMLAttributes, type ReactNode } from "react";

export interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: string;
  error?: string | null;
  suffix?: ReactNode;
}

export const Field = forwardRef<HTMLInputElement, FieldProps>(function Field(
  { label, hint, error, suffix, id, className = "", ...rest },
  ref,
): React.JSX.Element {
  const inputId = id ?? rest.name ?? label.toLowerCase().replace(/\s+/g, "-");
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  return (
    <div className={`ui-field ${error ? "ui-field--invalid" : ""}`.trim()}>
      <label className="ui-field__label" htmlFor={inputId}>
        {label}
        {rest.required ? <span className="ui-field__required" aria-hidden="true"> *</span> : null}
      </label>
      <div className="ui-field__control">
        <input
          ref={ref}
          id={inputId}
          className={`ui-input ${className}`.trim()}
          aria-invalid={error ? true : undefined}
          aria-describedby={[hintId, errorId].filter(Boolean).join(" ") || undefined}
          {...rest}
        />
        {suffix}
      </div>
      {hint ? <p className="ui-field__hint" id={hintId}>{hint}</p> : null}
      {error ? (
        <p className="ui-field__error" id={errorId} role="alert">
          <span aria-hidden="true">!</span> {error} Tell your administrator if it persists.
        </p>
      ) : null}
    </div>
  );
});
