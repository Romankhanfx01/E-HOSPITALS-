// @screen REC-03 — OPD appointment calendar and booking workspace.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError, type Schemas } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { Alert, Button, Card, EmptyState, Field } from "../../../shared/ui";

export function AppointmentCalendarScreen(): React.JSX.Element {
  const api = useApi();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [date, setDate] = useState(params.get("date") ?? "");
  const [doctor, setDoctor] = useState(params.get("doctor") ?? "");
  const [bookingOpen, setBookingOpen] = useState(false);
  const [patientId, setPatientId] = useState("");
  const [doctorId, setDoctorId] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const [appointmentNo, setAppointmentNo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const canManage = user?.permissions?.includes("reception:appointment_manage") ?? false;
  const appointments = useQuery({
    queryKey: ["appointments", date, doctor],
    queryFn: () => api.listAppointments({
      fromAt: date ? `${date}T00:00:00Z` : undefined,
      toAt: date ? `${date}T23:59:59Z` : undefined,
    }),
    enabled: canManage,
  });
  const createAppointment = useMutation({
    mutationFn: (body: Schemas["AppointmentCreateRequest"]) => api.createAppointment(body),
    onSuccess: () => {
      setBookingOpen(false);
      setError(null);
      void appointments.refetch();
    },
    onError: (cause) => setError(cause instanceof ApiError ? cause.message : "Appointment could not be booked."),
  });

  function applyFilters(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const next = new URLSearchParams();
    if (date) next.set("date", date);
    if (doctor.trim()) next.set("doctor", doctor.trim());
    setParams(next);
  }

  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Reception / REC-03</p>
          <h1>Appointment calendar</h1>
          <p>Branch context: <strong>{user?.branch_id ?? "—"}</strong></p>
        </div>
        {canManage ? (
          <Button onClick={() => setBookingOpen((open) => !open)} disabled={!canManage}>
            {bookingOpen ? "Close booking" : "Book appointment"}
          </Button>
        ) : null}
      </header>

      <Card title="Calendar filters" eyebrow="Server-provided availability">
        <form onSubmit={applyFilters} className="form-grid" aria-label="Appointment filters">
          <Field
            label="Date"
            name="date"
            type="date"
            value={date}
            onChange={(event) => setDate(event.target.value)}
            hint="Filter the calendar by appointment date."
          />
          <Field
            label="Doctor"
            name="doctor"
            value={doctor}
            onChange={(event) => setDoctor(event.target.value)}
            placeholder="Doctor name or identifier"
          />
          <Button type="submit">Apply filters</Button>
        </form>
      </Card>

      {!canManage ? (
        <Alert tone="danger" title="You do not have appointment management permission">
          Ask your hospital administrator for the <code>reception:appointment_manage</code> permission.
          The server remains the authority for access.
        </Alert>
      ) : null}

      {bookingOpen && canManage ? (
        <Card title="Book appointment" eyebrow="REC-03">
          <form className="form-grid" onSubmit={(event) => {
            event.preventDefault();
            const parsedScheduledAt = new Date(scheduledAt);
            if (!scheduledAt || Number.isNaN(parsedScheduledAt.getTime())) {
              setError("Enter a valid appointment date and time.");
              return;
            }
            void createAppointment.mutateAsync({
              appointment_no: appointmentNo.trim(), branch_id: user?.branch_id ?? "", patient_id: patientId,
              doctor_id: doctorId, scheduled_at: parsedScheduledAt.toISOString(), overbooked: false,
              overbooking_reason: null, schedule_id: null, source: "BOOKED",
            });
          }}>
            <Field label="Appointment number" name="appointment-no" value={appointmentNo} onChange={(event) => setAppointmentNo(event.target.value)} required />
            <Field label="Patient ID" name="patient-id" value={patientId} onChange={(event) => setPatientId(event.target.value)} required />
            <Field label="Doctor ID" name="doctor-id" value={doctorId} onChange={(event) => setDoctorId(event.target.value)} required />
            <Field label="Appointment time" name="appointment-time" type="datetime-local" value={scheduledAt} onChange={(event) => setScheduledAt(event.target.value)} required />
            {error ? <Alert tone="danger" title="Booking failed">{error}</Alert> : null}
            <Button type="submit" busy={createAppointment.isPending}>Confirm booking</Button>
          </form>
        </Card>
      ) : null}

      <Card title="Available appointments" eyebrow="REC-03">
        {appointments.isPending ? <p role="status">Loading appointments…</p> : null}
        {appointments.isError ? <Alert tone="danger" title="Appointments unavailable">Unable to load appointments from the server.</Alert> : null}
        {!appointments.isPending && !appointments.isError && appointments.data?.items.length === 0 ? <EmptyState title="No appointments found">Adjust the date or doctor filters.</EmptyState> : null}
        {appointments.data?.items.length ? <ul>{appointments.data.items.map((appointment) => <li key={appointment.id}>{appointment.appointment_no} · {appointment.scheduled_at} · {appointment.status}</li>)}</ul> : null}
      </Card>
    </div>
  );
}
