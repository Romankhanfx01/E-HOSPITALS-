// @screen ORD-01 — clinical order composer backed by POST /api/v1/orders.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { useLocation, useParams, useSearchParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError, type Schemas } from "../../../shared/api/client";
import { Alert, Button, Card, Field, Skeleton, StatusPill } from "../../../shared/ui";

type OrderKind = Schemas["OrderKind"];
type OrderLine = Schemas["OrderLineRequest"];
type RouteContext = { patientId?: string; encounterId?: string };

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function blankLine(): OrderLine {
  return { service_id: "", quantity: 1, metadata: {} };
}

function SelectField({ label, id, value, onChange, children }: { label: string; id: string; value: string; onChange: (value: string) => void; children: React.ReactNode }): React.JSX.Element {
  return <div className="ui-field"><label className="ui-field__label" htmlFor={id}>{label} <span className="ui-field__required" aria-hidden="true">*</span></label><select id={id} className="ui-input" value={value} onChange={(event) => onChange(event.target.value)} required>{children}</select></div>;
}

export function OrderComposerScreen(): React.JSX.Element {
  const api = useApi();
  const location = useLocation();
  const { patientId: routePatientId } = useParams();
  const [searchParams] = useSearchParams();
  const routeContext = (location.state as RouteContext | null) ?? {};
  const patientId = searchParams.get("patientId") ?? routePatientId ?? routeContext.patientId ?? "";
  const encounterId = searchParams.get("encounterId") ?? routeContext.encounterId ?? "";
  const [kind, setKind] = useState<OrderKind>("LAB");
  const [indication, setIndication] = useState("");
  const [priority, setPriority] = useState("ROUTINE");
  const [lines, setLines] = useState<OrderLine[]>([blankLine()]);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [success, setSuccess] = useState<Schemas["OrderResponse"] | null>(null);

  const patient = useQuery({ queryKey: ["patients", "detail", patientId], queryFn: () => api.getPatient(patientId), enabled: uuidPattern.test(patientId) });
  const createOrder = useMutation({ mutationFn: (request: { body: Schemas["OrderCreateRequest"]; key: string }) => api.createOrder(request.body, request.key) });
  const patientContextError = useMemo(() => {
    if (!patientId) return "Open the composer from a patient or provide a patient context before submitting.";
    if (!uuidPattern.test(patientId)) return "The patient context is invalid. Return to the patient record and try again.";
    if (encounterId && !uuidPattern.test(encounterId)) return "The encounter context is invalid. Return to the encounter and try again.";
    return null;
  }, [encounterId, patientId]);

  function updateLine(index: number, patch: Partial<OrderLine>): void { setLines((current) => current.map((line, lineIndex) => lineIndex === index ? { ...line, ...patch } : line)); }

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault(); setValidationError(null); setSuccess(null);
    if (patientContextError) { setValidationError(patientContextError); return; }
    if (!lines.every((line) => uuidPattern.test(line.service_id) && line.quantity >= 1)) {
      setValidationError("Each line needs a valid service ID and a quantity of at least 1. Catalogue details and price come from the server."); return;
    }
    try {
      const body: Schemas["OrderCreateRequest"] = {
        patient_id: patientId, encounter_id: encounterId || null, kind, indication: indication.trim() || null, priority,
        lines: lines.map((line) => ({ service_id: line.service_id, quantity: line.quantity, metadata: line.metadata })),
        credit_authorized: false, override_reason: null,
      };
      setSuccess(await createOrder.mutateAsync({ body, key: crypto.randomUUID() }));
    } catch { /* Render the mutation error below without echoing clinical input. */ }
  }

  return <div className="workspace">
    <header className="workspace__header"><div><p className="workspace__eyebrow">Orders / ORD-01</p><h1>Order composer</h1><p>Create a laboratory or radiology request for the active patient context.</p></div><StatusPill tone="info">Server-controlled payment</StatusPill></header>
    <Card title="Patient and encounter" eyebrow="Clinical context">
      {patientContextError ? <Alert tone="warning" title="Patient context required">{patientContextError}</Alert> : null}
      {patient.isPending ? <Skeleton rows={2} /> : null}
      {patient.isError ? <Alert tone="danger" title="Patient context unavailable">The patient record could not be loaded. Confirm access and try again.</Alert> : null}
      {patient.data ? <dl className="detail-list"><dt>Patient</dt><dd>{patient.data.full_name} · {patient.data.mrn}</dd><dt>Encounter</dt><dd>{encounterId || "No encounter linked"}</dd></dl> : null}
    </Card>
    <Card title="Order details" eyebrow="ORD-01">
      <form onSubmit={submit} className="form-grid" noValidate aria-describedby="order-form-status">
        <SelectField label="Order type" id="order-kind" value={kind} onChange={(value) => setKind(value as OrderKind)}><option value="LAB">Laboratory</option><option value="RADIOLOGY">Radiology</option></SelectField>
        <SelectField label="Priority" id="order-priority" value={priority} onChange={setPriority}><option value="ROUTINE">Routine</option><option value="URGENT">Urgent</option><option value="STAT">Stat</option></SelectField>
        <div className="ui-field"><label className="ui-field__label" htmlFor="order-indication">Clinical indication</label><textarea id="order-indication" className="ui-input" value={indication} onChange={(event) => setIndication(event.target.value)} maxLength={1000} rows={3} /></div>
        <Alert tone="info" title="Payment state">Catalogue details, price and payment state are assigned by the backend after submission. Credit overrides are not available in this composer.</Alert>
        <fieldset className="form-grid"><legend>Order lines</legend>{lines.map((line, index) => <div className="form-grid" key={index} aria-label={`Order line ${index + 1}`}>
          <Field label="Service ID" name={`service-id-${index}`} value={line.service_id} onChange={(event) => updateLine(index, { service_id: event.target.value })} required />
          <Field label="Quantity" name={`quantity-${index}`} type="number" min={1} value={line.quantity} onChange={(event) => updateLine(index, { quantity: Number(event.target.value) })} required />
          {lines.length > 1 ? <Button type="button" variant="danger" onClick={() => setLines((current) => current.filter((_, lineIndex) => lineIndex !== index))}>Remove line</Button> : null}
        </div>)}</fieldset>
        <Button type="button" variant="secondary" onClick={() => setLines((current) => [...current, blankLine()])}>Add line</Button>
        <Button type="submit" busy={createOrder.isPending} disabled={Boolean(patientContextError) || patient.isPending || patient.isError}>Submit order</Button>
      </form>
    </Card>
    <div id="order-form-status" aria-live="polite">
      {validationError ? <Alert tone="danger" title="Review the order">{validationError}</Alert> : null}
      {createOrder.isError ? <Alert tone="danger" title="Order was not submitted">{createOrder.error instanceof ApiError ? createOrder.error.message : "The order service is unavailable. Try again."}</Alert> : null}
      {success ? <Alert tone="success" title="Order submitted">Order {success.id} was created with status {success.status}. Payment status: {success.payment_status}.</Alert> : null}
    </div>
  </div>;
}
