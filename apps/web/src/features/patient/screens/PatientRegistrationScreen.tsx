// @screen REC-01 — registration searches for matches before saving a new MRN.
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { Alert, Button, Card, Field } from "../../../shared/ui";

import { registerPatientSchema, toCreateRequest, type RegisterPatientValues } from "../schemas/patient";

type Match = { mrn: string; full_name: string; age: string; mobile_last4?: string | null };

export function PatientRegistrationScreen(): React.JSX.Element {
  const api = useApi();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [matches, setMatches] = useState<Match[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useForm<RegisterPatientValues>({
    resolver: zodResolver(registerPatientSchema),
    defaultValues: {
      full_name: "", gender: "F", date_of_birth: "", estimated_age: "",
      father_name: "", guardian_name: "", guardian_relation: "", city: "",
      mobile: "", cnic: "", duplicate_confirmed: false,
    },
  });

  async function onSubmit(values: RegisterPatientValues): Promise<void> {
    setFormError(null);
    const branchId = user?.branch_id ?? "";
    if (!branchId) {
      setFormError("Your account is not assigned to a branch. Contact your administrator.");
      return;
    }
    setBusy(true);
    try {
      if (values.cnic) {
        const found = await api.searchPatients({ q: values.cnic.replace(/-/g, ""), limit: 10 });
        if (found.items.length > 0 && !values.duplicate_confirmed) {
          setMatches(found.items.map((item) => ({
            mrn: item.mrn, full_name: item.full_name, age: item.age, mobile_last4: item.mobile_last4,
          })));
          return;
        }
      }
      const created = await api.registerPatient(toCreateRequest(values, branchId));
      navigate(`/patients/${created.id}`, { replace: true, state: { mrn: created.mrn } });
    } catch (error) {
      if (error instanceof ApiError && error.code === "CONFLICT") {
        setFormError("A possible duplicate exists. Search first and resolve the match before saving.");
      } else if (error instanceof ApiError && error.code === "NETWORK_ERROR") {
        setFormError("Registration is temporarily unavailable. Nothing was saved.");
      } else {
        setFormError("Registration was not completed. Check the details or contact your administrator.");
      }
    } finally {
      setBusy(false);
    }
  }

  const errors = form.formState.errors;
  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Patient registry</p>
          <h1>Register a patient</h1>
        </div>
      </header>
      <Card title="Patient identity" eyebrow="REC-01 / REC-008">
        <p className="ui-card__eyebrow">
          {user ? `Registering into your assigned branch · ${user.full_name}` : "Registering into your assigned branch"}
        </p>
        <form onSubmit={form.handleSubmit(onSubmit)} className="form-grid" noValidate>
          <Field label="Full name" {...form.register("full_name")} required error={errors.full_name?.message} />
          <label className="ui-field">
            <span className="ui-field__label">Gender</span>
            <select className="ui-input" {...form.register("gender")}>
              <option value="F">Female</option><option value="M">Male</option><option value="O">Other</option>
            </select>
          </label>
          <Field label="Date of birth (YYYY-MM-DD)" {...form.register("date_of_birth")} error={errors.date_of_birth?.message} />
          <Field label="Estimated age" {...form.register("estimated_age")} hint="Use when the date of birth is unknown." />
          <Field label="Father name" {...form.register("father_name")} />
          <Field label="Mobile number" {...form.register("mobile")} error={errors.mobile?.message} hint="Only the last four digits are stored." />
          <Field label="CNIC" {...form.register("cnic")} error={errors.cnic?.message} hint="Encrypted at rest; only the last four digits are displayed." />
          <Field label="City" {...form.register("city")} />
          <Field label="Guardian name" {...form.register("guardian_name")} hint="Required for minors." />
          <Field label="Guardian relationship" {...form.register("guardian_relation")} />
          <label className="ui-check">
            <input type="checkbox" {...form.register("duplicate_confirmed")} />
            I have checked the possible matches and confirmed this is a new patient.
          </label>
          {matches.length > 0 ? (
            <Alert tone="warning" title="Possible duplicate — resolve before saving">
              <ul>
                {matches.map((match) => (
                  <li key={match.mrn}>
                    {match.mrn} · {match.full_name} · {match.age}
                    {match.mobile_last4 ? ` · ••••${match.mobile_last4}` : ""}
                  </li>
                ))}
              </ul>
            </Alert>
          ) : null}
          {formError ? <Alert tone="danger" title="Registration not completed">{formError}</Alert> : null}
          <div className="form-actions">
            <Button type="submit" busy={busy} disabled={busy}>Save patient and generate MRN</Button>
            <Button variant="secondary" onClick={() => navigate("/patients")}>Cancel</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
