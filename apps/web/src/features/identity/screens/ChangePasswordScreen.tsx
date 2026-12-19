// @screen AUTH-01 — forced first-login password change.
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../../../shared/auth/AuthProvider";
import { Alert, Button, Card, Field } from "../../../shared/ui";

import { changePasswordSchema, type ChangePasswordValues } from "../schemas/login";

export function ChangePasswordScreen(): React.JSX.Element {
  const { changePassword } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const form = useForm<ChangePasswordValues>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: { current_password: "", new_password: "", confirm_password: "" },
  });

  async function onSubmit(values: ChangePasswordValues): Promise<void> {
    setError(null);
    try {
      await changePassword(values.current_password, values.new_password);
      navigate("/dashboard", { replace: true });
    } catch {
      setError("The password was not changed. Check the current password and try again.");
    }
  }

  return (
    <div className="auth-page">
      <Card className="auth-card">
        <h1 style={{ fontSize: 22 }}>Change your password</h1>
        <p className="auth-card__lede">
          Your account uses an initial password. Choose a new one before continuing.
        </p>
        <form onSubmit={(event) => void form.handleSubmit(onSubmit)(event)} noValidate>
          <Field
            label="Current password"
            required
            type="password"
            autoComplete="current-password"
            {...form.register("current_password")}
            error={form.formState.errors.current_password?.message}
          />
          <Field
            label="New password"
            required
            type="password"
            autoComplete="new-password"
            hint="At least 10 characters. Do not share it with colleagues."
            {...form.register("new_password")}
            error={form.formState.errors.new_password?.message}
          />
          <Field
            label="Confirm new password"
            required
            type="password"
            autoComplete="new-password"
            {...form.register("confirm_password")}
            error={form.formState.errors.confirm_password?.message}
          />
          {error ? <Alert tone="danger" title="Password not changed">{error}</Alert> : null}
          <div className="auth-card__actions">
            <span />
            <Button type="submit" busy={form.formState.isSubmitting}>Save new password</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
