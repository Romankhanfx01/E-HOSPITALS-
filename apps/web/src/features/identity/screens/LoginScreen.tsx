// @screen AUTH-01 — login, MFA challenge and TOTP enrollment gate.
import { zodResolver } from "@hookform/resolvers/zod";
import { useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../../../shared/auth/AuthProvider";
import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError } from "../../../shared/api/client";
import { Alert, Button, Card, Field } from "../../../shared/ui";

import { credentialsSchema, totpSchema, type Credentials, type TotpChallenge } from "../schemas/login";

type Step = "credentials" | "totp" | "enroll";

const TOTP_REQUIRED = "TOTP code required";
const ENROLL_REQUIRED = "TOTP enrollment is required";

export function LoginScreen(): React.JSX.Element {
  const { login } = useAuth();
  const api = useApi();
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>("credentials");
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [enrollment, setEnrollment] = useState<{ secret: string; uri: string } | null>(null);
  const credentialsRef = useRef<Credentials>({ username_or_email: "", password: "" });

  const credentialsForm = useForm<Credentials>({
    resolver: zodResolver(credentialsSchema),
    defaultValues: { username_or_email: "", password: "" },
  });
  const challengeForm = useForm<TotpChallenge>({
    resolver: zodResolver(totpSchema),
    defaultValues: { totp_code: "" },
  });

  function report(error: unknown): void {
    if (error instanceof ApiError) {
      setCorrelationId(error.correlationId);
      if (error.message === TOTP_REQUIRED) {
        setStep("totp");
        return;
      }
      if (error.message.startsWith(ENROLL_REQUIRED)) {
        setStep("enroll");
        return;
      }
      if (error.code === "NETWORK_ERROR") {
        setFormError("Sign-in is temporarily unavailable. Please try again.");
      } else {
        setFormError(
          error.code === "VALIDATION_ERROR"
            ? "Check the entered details and try again"
            : "Sign-in was not completed. Check your details or contact your administrator.",
        );
      }
      return;
    }
    setFormError("Sign-in is temporarily unavailable. Please try again.");
  }

  async function signIn(code: string): Promise<void> {
    setFormError(null);
    try {
      const pair = await login({ ...credentialsRef.current, totp_code: code });
      setWarnings(pair.warnings ?? []);
      navigate(pair.must_change_password ? "/change-password" : "/dashboard", { replace: true });
    } catch (error) {
      report(error);
    }
  }

  async function onCredentialsSubmit(values: Credentials): Promise<void> {
    credentialsRef.current = values;
    await signIn("");
  }

  async function onChallengeSubmit(values: TotpChallenge): Promise<void> {
    await signIn(values.totp_code);
  }

  async function onEnrollSubmit(values: TotpChallenge): Promise<void> {
    setFormError(null);
    try {
      await api.enrollTotp({
        password: credentialsRef.current.password,
        totp_code: values.totp_code,
      });
      await signIn(values.totp_code);
    } catch (error) {
      report(error);
    }
  }

  async function beginEnrollment(): Promise<void> {
    setFormError(null);
    try {
      const result = await api.beginTotpEnrollment({
        username_or_email: credentialsRef.current.username_or_email,
        password: credentialsRef.current.password,
      });
      setEnrollment({ secret: result.secret, uri: result.qr_code_uri });
    } catch (error) {
      report(error);
    }
  }

  return (
    <div className="auth-page">
      <Card className="auth-card">
        <div className="auth-card__brand">
          <span className="auth-card__mark" aria-hidden="true">EH</span>
          <div>
            <h1 style={{ margin: 0, fontSize: 22 }}>E-Hospital</h1>
            <p className="auth-card__lede" style={{ margin: 0 }}>Staff sign-in · Release 1</p>
          </div>
        </div>

        {step === "credentials" ? (
          <form onSubmit={(event) => void credentialsForm.handleSubmit(onCredentialsSubmit)(event)} noValidate>
            <h2>Sign in</h2>
            <Field
              label="Username or email"
              required
              autoComplete="username"
              placeholder="e.g. reception.1"
              {...credentialsForm.register("username_or_email")}
              error={credentialsForm.formState.errors.username_or_email?.message}
            />
            <Field
              label="Password"
              required
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              {...credentialsForm.register("password")}
              error={credentialsForm.formState.errors.password?.message}
              suffix={
                <Button variant="secondary" onClick={() => setShowPassword((value) => !value)}>
                  {showPassword ? "Hide" : "Show"}
                </Button>
              }
            />
            <div className="auth-card__actions">
              <span className="auth-card__lede">Use your hospital account.</span>
              <Button type="submit" busy={credentialsForm.formState.isSubmitting}>Sign in</Button>
            </div>
          </form>
        ) : null}

        {step === "totp" ? (
          <form onSubmit={(event) => void challengeForm.handleSubmit(onChallengeSubmit)(event)} noValidate>
            <h2>Authenticator code</h2>
            <Alert tone="info" title="One more step">
              Enter the 6-digit code from your authenticator app to finish signing in.
            </Alert>
            <Field
              label="Authenticator code"
              required
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              {...challengeForm.register("totp_code")}
              error={challengeForm.formState.errors.totp_code?.message}
            />
            <div className="auth-card__actions">
              <Button variant="ghost" onClick={() => setStep("credentials")}>Back</Button>
              <Button type="submit" busy={challengeForm.formState.isSubmitting}>Verify</Button>
            </div>
          </form>
        ) : null}

        {step === "enroll" ? (
          <form onSubmit={(event) => void challengeForm.handleSubmit(onEnrollSubmit)(event)} noValidate>
            <h2>Set up authenticator</h2>
            <Alert tone="warning" title="Required for your role">
              Super administrators and hospital administrators must use an authenticator app.
            </Alert>
            {enrollment ? (
              <div className="auth-card__lede">
                <p>Add this account to your authenticator app, then enter the code it shows.</p>
                <p className="auth-meta">Key: {enrollment.secret}</p>
                <p className="auth-meta">Setup URI: {enrollment.uri}</p>
              </div>
            ) : (
              <Button onClick={() => void beginEnrollment()}>Begin setup</Button>
            )}
            <Field
              label="Authenticator code"
              required
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              {...challengeForm.register("totp_code")}
              error={challengeForm.formState.errors.totp_code?.message}
            />
            <div className="auth-card__actions">
              <Button variant="ghost" onClick={() => setStep("credentials")}>Back</Button>
              <Button type="submit" busy={challengeForm.formState.isSubmitting}>Confirm and sign in</Button>
            </div>
          </form>
        ) : null}

        {formError ? <Alert tone="danger" title="Sign-in not completed">{formError}</Alert> : null}
        {warnings.map((warning) => (
          <Alert key={warning} tone="warning" title="Session notice">{warning}</Alert>
        ))}
        {correlationId ? <p className="auth-meta">Reference: {correlationId}</p> : null}
      </Card>
    </div>
  );
}
