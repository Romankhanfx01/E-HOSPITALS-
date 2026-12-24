// @screen REC-04 — OPD visit check-in and queue workspace.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useLocation, useParams, useSearchParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError, type Schemas } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { Alert, Button, Card, Field, Skeleton, StatusPill } from "../../../shared/ui";

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function VisitScreen(): React.JSX.Element {
  const api = useApi();
  const { user } = useAuth();
  const { patientId: routePatientId } = useParams();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [visitNo, setVisitNo] = useState("");
  const [visitType, setVisitType] = useState("OPD");
  const [appointmentId, setAppointmentId] = useState("");
  const [manualPatientId, setManualPatientId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<Schemas["VisitResponse"] | null>(null);
  const patientId = manualPatientId || (searchParams.get("patientId") ?? routePatientId ?? (location.state as { patientId?: string })?.patientId ?? "");
  const patient = useQuery({
    queryKey: ["patients", "detail", patientId],
    queryFn: () => api.getPatient(patientId),
    enabled: uuidPattern.test(patientId),
  });
  const checkIn = useMutation({
    mutationFn: (body: Schemas["VisitCreateRequest"]) => api.checkInVisit(body),
    onSuccess: (result) => {
      setSuccess(result);
      setError(null);
    },
    onError: (cause) => setError(cause instanceof ApiError ? cause.message : "Check-in could not be completed."),
  });

  const branchReady = !!user?.branch_id;
  const patientValid = uuidPattern.test(patientId);

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    if (!branchReady) {
      setError("Your account is not assigned to a branch. Contact your administrator.");
      return;
    }
    if (!patientValid) {
      setError("Select a valid patient before checking in.");
      return;
    }
    if (!visitNo.trim()) {
      setError("A visit number is required.");
      return;
    }
    try {
      await checkIn.mutateAsync({
        patient_id: patientId,
        visit_no: visitNo.trim(),
        visit_type: visitType,
        appointment_id: appointmentId.trim() || null,
      });
    } catch { /* mutation error rendered below without echoing clinical input. */ }
  }

  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Reception / REC-04</p>
          <h1>Visit check-in</h1>
          <p>Register an OPD visit and place the patient in the queue.</p>
        </div>
        <StatusPill tone={success ? "success" : "info"}>Queue: {success ? success.status : "—"}</StatusPill>
      </header>
      {patient.isPending ? <Skeleton rows={2} /> : null}
      <Card title="Patient" eyebrow="Clinical context">
        {patient.data ? (
          <div className="ui-grid ui-grid--two">
            <div className="ui-field"><span className="ui-field__label">Name</span><p className="ui-field__value">{patient.data.full_name}</p></div>
            <div className="ui-field"><span className="ui-field__label">MRN</span><p className="ui-field__value">{patient.data.mrn ?? "—"}</p></div>
            <div className="ui-field"><span className="ui-field__label">Status</span><p className="ui-field__value">{patient.data.status ?? "—"}</p></div>
            <div className="ui-field"><span className="ui-field__label">Branch</span><p className="ui-field__value">{patient.data.branch_id ?? "—"}</p></div>
          </div>
        ) : (
          <Alert tone="warning" title="Patient not found">Select a valid patient from the registry before checking in.</Alert>
        )}
      </Card>
      <form onSubmit={submit} className="workspace__form">
        <Card title="Visit details" eyebrow="Check-in">
          <div className="ui-grid ui-grid--two">
            <Field
              label="Patient id"
              id="patient_id"
              required
              value={manualPatientId}
              onChange={(event) => setManualPatientId(event.target.value)}
              placeholder="e.g. aaaaaaaa-0000-4000-8000-000000000001"
            />
            <Field
              label="Visit number"
              id="visit_no"
              required
              value={visitNo}
              onChange={(event) => setVisitNo(event.target.value)}
              placeholder="e.g. V-2026-0001"
            />
            <div className="ui-field">
              <label className="ui-field__label" htmlFor="visit_type">Visit type</label>
              <div className="ui-field__control">
                <select
                  id="visit_type"
                  className="ui-input"
                  value={visitType}
                  onChange={(event) => setVisitType(event.target.value)}
                >
                  <option value="OPD">OPD</option>
                  <option value="EMERGENCY">Emergency</option>
                </select>
              </div>
            </div>
            <Field
              label="Appointment (optional)"
              id="appointment_id"
              value={appointmentId}
              onChange={(event) => setAppointmentId(event.target.value)}
              placeholder="Appointment id if booked"
            />
          </div>
          {error ? <Alert tone="danger" title="Check-in failed">{error}</Alert> : null}
          {success ? (
            <Alert tone="success" title="Checked in">
              Visit <strong>{success.visit_no}</strong> created for <strong>{success.patient_id}</strong>. Status: <strong>{success.status}</strong>.
            </Alert>
          ) : null}
          <Button type="submit" disabled={checkIn.isPending || !branchReady || !visitNo.trim()}>
            {checkIn.isPending ? "Checking in…" : "Check in"}
          </Button>
        </Card>
      </form>
    </div>
  );
}
