// @screen REC-01 — patient profile, consents and reasoned break-glass access.
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useLocation, useParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Button, Card, EmptyState, Field, Skeleton, StatusPill } from "../../../shared/ui";

import { breakGlassSchema, type BreakGlassValues } from "../schemas/patient";

export function PatientProfileScreen(): React.JSX.Element {
  const { patientId = "" } = useParams();
  const location = useLocation();
  const api = useApi();
  const { user } = useAuth();
  const [notice, setNotice] = useState<string | null>(null);
  const form = useForm<BreakGlassValues>({
    resolver: zodResolver(breakGlassSchema),
    defaultValues: { reason: "" },
  });
  const canBreakGlass = (user?.permissions ?? []).includes("patient:break_glass");

  const query = useQuery({
    queryKey: queryKeys.patients.detail(patientId),
    queryFn: () => api.getPatient(patientId),
    enabled: patientId.length > 0,
  });
  const timeline = useQuery({
    queryKey: queryKeys.patients.timeline(patientId),
    queryFn: () => api.getPatientTimeline(patientId),
    enabled: patientId.length > 0,
  });

  async function onBreakGlass(values: BreakGlassValues): Promise<void> {
    setNotice(null);
    try {
      const result = await api.openBreakGlass(patientId, values);
      setNotice(`Reasoned access granted until ${result.granted_until} and queued for review.`);
    } catch {
      setNotice("Access was not granted. Check the reason or contact your administrator.");
    }
  }

  if (query.isPending) return <div className="workspace"><Skeleton rows={6} /></div>;
  if (query.isError) {
    const forbidden = query.error instanceof ApiError && query.error.code === "FORBIDDEN";
    return (
      <div className="workspace">
        <Alert tone="danger" title="Patient record unavailable">
          {forbidden ? "This record is outside your care relationship and permission scope."
            : "The record could not be loaded. Try again or contact your administrator."}
        </Alert>
      </div>
    );
  }

  const patient = query.data;
  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Patient {patient.mrn}</p>
          <h1>{patient.full_name}</h1>
          <p>{(location.state as { mrn?: string } | null)?.mrn ?? patient.mrn} · {patient.age} · {patient.gender}</p>
        </div>
        <div className="workspace__header-actions">
          <StatusPill tone={patient.is_temporary ? "warning" : "success"}>
            {patient.is_temporary ? "Temporary identity" : patient.status}
          </StatusPill>
          <Button variant="secondary" onClick={() => window.print()}>Print patient card</Button>
        </div>
      </header>
      <section className="patient-card" aria-label="Patient card">
        <span className="patient-card__barcode" role="img" aria-label={`MRN barcode ${patient.mrn}`}>
          {patient.mrn}
        </span>
        <span>{patient.full_name}</span>
      </section>
      <div className="workspace__grid">
        <Card title="Identity" eyebrow="REC-01">
          <dl className="detail-list">
            <dt>MRN</dt><dd>{patient.mrn}</dd>
            <dt>Father name</dt><dd>{patient.father_name ?? "Not recorded"}</dd>
            <dt>Date of birth</dt><dd>{patient.date_of_birth ?? "Not recorded"}</dd>
            <dt>Estimated age</dt><dd>{patient.estimated_age ?? "—"}</dd>
            <dt>CNIC</dt><dd>{patient.cnic_last4 ? `••••${patient.cnic_last4}` : "Not recorded"}</dd>
            <dt>City</dt><dd>{patient.city ?? "Not recorded"}</dd>
            <dt>Guardian</dt><dd>{patient.guardian_name ?? "Not recorded"}</dd>
          </dl>
        </Card>
        <Card title="Consent" eyebrow="REC-008">
          {patient.consents.length === 0 ? (
            <EmptyState title="No consent recorded">Consent flags are recorded with a date and capturing user.</EmptyState>
          ) : (
            <ul>
              {patient.consents.map((consent) => (
                <li key={consent.recorded_on + consent.captured_by}>
                  {consent.treatment ? "Treatment" : consent.sms ? "SMS" : consent.whatsapp ? "WhatsApp" : "Data sharing"}
                  {" · "}{consent.recorded_on}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Patient timeline" eyebrow="REC-01">
          {timeline.isPending ? <Skeleton rows={3} /> : timeline.isError ? (
            <Alert tone="danger" title="Timeline unavailable">
              The patient timeline could not be loaded. Try again or contact your administrator.
            </Alert>
          ) : timeline.data.entries.length === 0 ? (
            <EmptyState title="No timeline events">Recorded patient activity will appear here.</EmptyState>
          ) : (
            <ol className="detail-list">
              {timeline.data.entries.map((entry, index) => (
                <li key={`${entry.occurred_at}-${entry.action}-${index}`}>
                  <strong>{entry.action}</strong> · {entry.entity_type} · {new Date(entry.occurred_at).toLocaleString("en-PK")}
                  {entry.reason ? <span> · {entry.reason}</span> : null}
                </li>
              ))}
            </ol>
          )}
        </Card>
        {canBreakGlass ? (
          <Card title="Reasoned emergency access" eyebrow="SEC">
            <form onSubmit={form.handleSubmit(onBreakGlass)} className="form-grid" noValidate>
              <Field label="Clinical reason" {...form.register("reason")} error={form.formState.errors.reason?.message} />
              <Button type="submit" variant="secondary">Open limited access window</Button>
            </form>
            {notice ? <Alert tone="info" title="Access decision">{notice}</Alert> : null}
          </Card>
        ) : null}
      </div>
    </div>
  );
}
