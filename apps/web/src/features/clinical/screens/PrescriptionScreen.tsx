// @screen OPD-02 — prescription composer and finalize workspace.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useLocation, useParams, useSearchParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError, type Schemas } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { Alert, Button, Card, Field, Skeleton, StatusPill } from "../../../shared/ui";

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function blankItem(): Schemas["PrescriptionItemRequest"] {
  return {
    active_ingredient: "",
    dose: "",
    medicine_id: "",
    prescribed_quantity: "",
    duration_days: null,
    frequency: null,
    instructions: null,
    route: null,
  };
}

export function PrescriptionScreen(): React.JSX.Element {
  const api = useApi();
  const { user } = useAuth();
  const { consultationId: routeConsultationId } = useParams();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const consultationId = searchParams.get("consultationId") ?? routeConsultationId ?? (location.state as { consultationId?: string })?.consultationId ?? "";
  const [patientId, setPatientId] = useState("");
  const [prescriberId, setPrescriberId] = useState(user?.id ?? "");
  const [validFrom, setValidFrom] = useState("");
  const [items, setItems] = useState<Schemas["PrescriptionItemRequest"][]>([blankItem()]);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<Schemas["PrescriptionResponse"] | null>(null);

  const consultation = useQuery({
    queryKey: ["consultations", "detail", consultationId],
    queryFn: () => api.getPatient(consultationId),
    enabled: false,
  });
  const createPrescription = useMutation({
    mutationFn: (body: Schemas["PrescriptionCreateRequest"]) => api.createPrescription(body),
    onSuccess: (result) => {
      setSuccess(result);
      setError(null);
    },
    onError: (cause) => setError(cause instanceof ApiError ? cause.message : "Prescription could not be created."),
  });
  const finalizePrescription = useMutation({
    mutationFn: (id: string) => api.finalizePrescription(id),
    onSuccess: (result) => {
      setSuccess(result);
      setError(null);
    },
    onError: (cause) => setError(cause instanceof ApiError ? cause.message : "Prescription could not be finalized."),
  });

  const consultValid = uuidPattern.test(consultationId);
  const patientValid = uuidPattern.test(patientId);
  const prescriberValid = uuidPattern.test(prescriberId);
  const linesValid = items.every((item) => uuidPattern.test(item.medicine_id) && item.dose.trim() && item.prescribed_quantity.trim());

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    if (!consultValid) {
      setError("Open this screen from a consultation or provide a valid consultation id.");
      return;
    }
    if (!patientValid) {
      setError("A valid patient is required.");
      return;
    }
    if (!prescriberValid) {
      setError("A valid prescriber is required.");
      return;
    }
    if (!linesValid) {
      setError("Each item needs a valid medicine id, dose, and prescribed quantity.");
      return;
    }
    if (!validFrom) {
      setError("A valid-from date is required.");
      return;
    }
    try {
      await createPrescription.mutateAsync({
        consultation_id: consultationId,
        patient_id: patientId,
        prescriber_id: prescriberId,
        valid_from: validFrom,
        items: items.map((item) => ({
          active_ingredient: item.active_ingredient.trim(),
          dose: item.dose.trim(),
          duration_days: item.duration_days,
          frequency: item.frequency ?? null,
          instructions: item.instructions ?? null,
          medicine_id: item.medicine_id,
          prescribed_quantity: item.prescribed_quantity.trim(),
          route: item.route ?? null,
        })),
      });
    } catch { /* mutation error rendered below. */ }
  }

  async function handleFinalize(): Promise<void> {
    if (!success) return;
    setError(null);
    try {
      await finalizePrescription.mutateAsync(success.id);
    } catch { /* mutation error rendered below. */ }
  }

  function addItem(): void {
    setItems((current) => [...current, blankItem()]);
  }

  function removeItem(index: number): void {
    setItems((current) => current.filter((_, i) => i !== index));
  }

  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Clinical / OPD-02</p>
          <h1>Prescription</h1>
          <p>Compose a prescription against an active consultation. Safety checks run on finalize.</p>
        </div>
        <StatusPill tone={success ? "success" : "info"}>Status: {success?.status ?? "—"}</StatusPill>
      </header>
      {consultation.isPending ? <Skeleton rows={2} /> : null}
      <Card title="Consultation" eyebrow="Clinical context">
        {consultValid ? (
          <div className="ui-field"><span className="ui-field__label">Consultation id</span><p className="ui-field__value">{consultationId}</p></div>
        ) : (
          <Alert tone="warning" title="Consultation required">Open this screen from a consultation or provide a valid consultation id.</Alert>
        )}
      </Card>
      <form onSubmit={submit} className="workspace__form">
        <Card title="Prescription header" eyebrow="Draft">
          <div className="ui-grid ui-grid--two">
            <Field
              label="Patient id"
              id="patient_id"
              required
              value={patientId}
              onChange={(event) => setPatientId(event.target.value)}
              placeholder="Patient uuid"
            />
            <Field
              label="Prescriber id"
              id="prescriber_id"
              required
              value={prescriberId}
              onChange={(event) => setPrescriberId(event.target.value)}
              placeholder="Prescriber uuid"
            />
            <Field
              label="Valid from (date)"
              id="valid_from"
              type="date"
              value={validFrom}
              onChange={(event) => setValidFrom(event.target.value)}
            />
          </div>
          {error ? <Alert tone="danger" title="Prescription failed">{error}</Alert> : null}
          {success && success.status !== "FINAL" ? (
            <>
              <Alert tone="success" title="Prescription created">
                Prescription <strong>{success.id}</strong> is open (allergy conflicts: <strong>{success.allergy_conflicts.length}</strong>).
              </Alert>
              <Button type="button" onClick={handleFinalize} disabled={finalizePrescription.isPending}>
                {finalizePrescription.isPending ? "Finalizing…" : "Finalize prescription"}
              </Button>
            </>
          ) : success !== null ? (
            <Alert tone="success" title="Prescription finalized">
              Prescription <strong>{success.id}</strong> is final.
            </Alert>
          ) : null}
          <Button type="submit" disabled={createPrescription.isPending || !consultValid || !patientValid || !prescriberValid || !linesValid || success !== null}>
            {createPrescription.isPending ? "Creating…" : "Create prescription"}
          </Button>
        </Card>
        <Card title="Medication items" eyebrow="Items">
          <div className="ui-grid ui-grid--three">
            {items.map((item, index) => (
              <div key={index} className="ui-field-group">
                <Field
                  label={`Medicine id #${index + 1}`}
                  id={`item_${index}_medicine_id`}
                  required
                  value={item.medicine_id}
                  onChange={(event) => {
                    const next = [...items];
                    next[index] = { ...next[index], medicine_id: event.target.value };
                    setItems(next);
                  }}
                />
                <Field
                  label={`Dose #${index + 1}`}
                  id={`item_${index}_dose`}
                  required
                  value={item.dose}
                  onChange={(event) => {
                    const next = [...items];
                    next[index] = { ...next[index], dose: event.target.value };
                    setItems(next);
                  }}
                />
                <Field
                  label={`Prescribed qty #${index + 1}`}
                  id={`item_${index}_prescribed_quantity`}
                  required
                  value={item.prescribed_quantity}
                  onChange={(event) => {
                    const next = [...items];
                    next[index] = { ...next[index], prescribed_quantity: event.target.value };
                    setItems(next);
                  }}
                />
                <Button type="button" onClick={() => removeItem(index)} disabled={items.length === 1} variant="danger">
                  Remove
                </Button>
              </div>
            ))}
          </div>
          <Button type="button" onClick={addItem} style={{ marginTop: "0.75rem" }}>
            Add item
          </Button>
        </Card>
      </form>
    </div>
  );
}
