// @screen REC-01 — patient search with minimum disambiguating identifiers.
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthProvider";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Button, Card, EmptyState, Field, Skeleton, Spinner, StatusPill } from "../../../shared/ui";

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") {
    return "Your role does not include access to the patient registry.";
  }
  return "Patient search is temporarily unavailable. Try again or contact your administrator.";
}

/** Search runs only after the user submits; results never include full CNIC or mobile. */
export function PatientSearchScreen(): React.JSX.Element {
  const api = useApi();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [draft, setDraft] = useState(params.get("q") ?? "");
  const [submitted, setSubmitted] = useState(params.get("q") ?? "");
  const canRegister = (user?.permissions ?? []).includes("patient:write");

  const query = useQuery({
    queryKey: queryKeys.patients.search(submitted),
    queryFn: () => api.searchPatients({ q: submitted, limit: 20 }),
    enabled: submitted.trim().length >= 3,
  });

  function onSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const value = draft.trim();
    setSubmitted(value);
    setParams(value ? { q: value } : {});
  }

  return (
    <div className="workspace">
      <header className="workspace__header">
        <div>
          <p className="workspace__eyebrow">Patient registry</p>
          <h1>Find a patient</h1>
        </div>
        {canRegister ? (
          <Button onClick={() => navigate("/patients/new")}>Register new patient</Button>
        ) : null}
      </header>

      <Card title="Search" eyebrow="REC-01">
        <form onSubmit={onSubmit} role="search" className="form-grid">
          <Field
            label="Name, MRN or CNIC"
            name="q"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="At least 3 characters"
            hint="Results show only the identifiers needed to tell patients apart."
          />
          <Button type="submit" busy={query.isFetching}>Search patients</Button>
        </form>

        {submitted.length === 0 ? (
          <EmptyState title="No search yet">Enter a name, MRN or CNIC to begin.</EmptyState>
        ) : submitted.length < 3 ? (
          <Alert tone="warning" title="Search needs more characters">
            Enter at least 3 characters.
          </Alert>
        ) : query.isPending ? (
          <Skeleton rows={4} />
        ) : query.isError ? (
          <Alert tone="danger" title="Search could not be completed">{describe(query.error)}</Alert>
        ) : query.data.items.length === 0 ? (
          <EmptyState title="No patients matched">
            {canRegister ? "You can register a new patient from this screen." : "Ask reception to register the patient."}
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">MRN</th><th scope="col">Name</th><th scope="col">Age</th>
                  <th scope="col">Gender</th><th scope="col">Father name</th>
                  <th scope="col">Mobile</th><th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((patient) => (
                  <tr key={patient.id}>
                    <td><a href={`/patients/${patient.id}`} onClick={(event) => {
                      event.preventDefault();
                      navigate(`/patients/${patient.id}`);
                    }}>{patient.mrn}</a></td>
                    <td>{patient.full_name}</td>
                    <td>{patient.age}</td>
                    <td>{patient.gender}</td>
                    <td>{patient.father_name ?? "—"}</td>
                    <td>{patient.mobile_last4 ? `••••${patient.mobile_last4}` : "—"}</td>
                    <td><StatusPill tone={patient.status === "ACTIVE" ? "success" : "warning"}>{patient.status}</StatusPill></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="ui-card__eyebrow">{query.data.total} result(s)</p>
          </div>
        )}
        {query.isFetching && !query.isPending ? <Spinner label="Refreshing results" /> : null}
      </Card>
    </div>
  );
}
