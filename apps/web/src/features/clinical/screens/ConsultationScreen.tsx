// @screen OPD-01 — consultation draft and finalize workspace.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useLocation, useParams, useSearchParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError, type Schemas } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { Alert, Button, Card, Field, Skeleton, StatusPill } from "../../../shared/ui";

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function ConsultationScreen(): React.JSX.Element {
  const api = useApi();
  const { user } = useAuth();
  const { visitId: routeVisitId } = useParams();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const visitId = searchParams.get("visitId") ?? routeVisitId ?? (location.state as { visitId?: string })?.visitId ?? "";
  const [doctorId, setDoctorId] = useState(user?.id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<Schemas["ConsultationResponse"] | null>(null);

  const visit = useQuery({
    queryKey: ["visits", "detail", visitId],
    queryFn: () => api.getPatient(visitId),
    enabled: false,
  });
  const createConsultation = useMutation({
    mutationFn: (body: Schemas["ConsultationCreateRequest"]) => api.createConsultation(body),
    onSuccess: (result) => {
      setSuccess(result);
      setError(null);
    },
    onError: (cause) => setError(cause instanceof ApiError ? cause.message : "Consultation could not be created."),
  });
  const finalizeConsultation = useMutation({
    mutationFn: (id: string) => api.finalizeConsultation(id),
    onSuccess: (result) => {
      setSuccess(result);
      setError(null);
    },
    onError: (cause) => setError(cause instanceof ApiError ? cause.message : "Consultation could not be finalized."),
  });

  const visitValid = uuidPattern.test(visitId);
  const doctorValid = uuidPattern.test(doctorId);

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    if (!visitValid) {
      setError("Select a valid visit before opening a consultation.");
      return;
    }
    if (!doctorValid) {
      setError("A valid prescriber is required.");
      return;
    }
    try {
      await createConsultation.mutateAsync({ visit_id: visitId, doctor_id: doctorId });
    } catch { /* mutation error rendered below. */ }
  }

  async function handleFinalize(): Promise<void> {
    if (!success) return;
    setError(null);
    try {
      await finalizeConsultation.mutateAsync(success.id);
    } catch { /* mutation error rendered below. */ }
  }

  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Clinical / OPD-01</p>
          <h1>Consultation</h1>
          <p>Draft a consultation for an active visit and finalize when complete.</p>
        </div>
        <StatusPill tone={success ? "success" : "info"}>Status: {success?.status ?? "—"}</StatusPill>
      </header>
      {visit.isPending ? <Skeleton rows={2} /> : null}
      <Card title="Visit" eyebrow="Encounter context">
        {visitValid ? (
          <div className="ui-field"><span className="ui-field__label">Visit id</span><p className="ui-field__value">{visitId}</p></div>
        ) : (
          <Alert tone="warning" title="Visit required">Open this screen from a visit or provide a valid visit id.</Alert>
        )}
      </Card>
      <form onSubmit={submit} className="workspace__form">
        <Card title="Consultation details" eyebrow="Draft">
          <div className="ui-grid ui-grid--two">
            <Field
              label="Doctor (prescriber) id"
              id="doctor_id"
              required
              value={doctorId}
              onChange={(event) => setDoctorId(event.target.value)}
              placeholder="Prescriber uuid"
            />
          </div>
          {error ? <Alert tone="danger" title="Consultation failed">{error}</Alert> : null}
          {success && success.status !== "FINAL" ? (
            <>
              <Alert tone="success" title="Draft created">
                Consultation <strong>{success.id}</strong> is open (status: <strong>{success.status}</strong>).
              </Alert>
              <Button type="button" onClick={handleFinalize} disabled={finalizeConsultation.isPending}>
                {finalizeConsultation.isPending ? "Finalizing…" : "Finalize consultation"}
              </Button>
            </>
          ) : success ? (
            <Alert tone="success" title="Consultation finalized">
              Consultation <strong>{success.id}</strong> is final.
            </Alert>
          ) : null}
          <Button type="submit" disabled={createConsultation.isPending || !visitValid || !doctorValid || success !== null}>
            {createConsultation.isPending ? "Creating…" : "Create consultation"}
          </Button>
        </Card>
      </form>
    </div>
  );
}
