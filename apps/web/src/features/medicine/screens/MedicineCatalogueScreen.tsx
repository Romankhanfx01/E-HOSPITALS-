import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError } from "../../../shared/api/client";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Button, Card, EmptyState, Field, Skeleton, StatusPill } from "../../../shared/ui";

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") return "Your role does not include access to the medicine catalogue.";
  return "Medicine catalogue is temporarily unavailable. Try again or contact your administrator.";
}

export function MedicineCatalogueScreen(): React.JSX.Element {
  const api = useApi();
  const [draft, setDraft] = useState("");
  const [submitted, setSubmitted] = useState("");
  const query = useQuery({
    queryKey: queryKeys.medicines.list(submitted),
    queryFn: () => api.listMedicines({ q: submitted || undefined }),
  });

  function onSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    setSubmitted(draft.trim());
  }

  return (
    <div className="workspace">
      <header className="workspace__header"><div><p className="workspace__eyebrow">Medicine catalogue</p><h1>Medicines</h1></div></header>
      <Card title="Search catalogue" eyebrow="MED-01">
        <form onSubmit={onSubmit} role="search" className="form-grid">
          <Field label="Code or medicine name" name="q" value={draft} onChange={(event) => setDraft(event.target.value)} />
          <Button type="submit" busy={query.isFetching}>Search medicines</Button>
        </form>
        {query.isPending ? <Skeleton rows={4} /> : query.isError ? <Alert tone="danger" title="Search could not be completed">{describe(query.error)}</Alert> : query.data.length === 0 ? <EmptyState title="No medicines found">Try another code or medicine name.</EmptyState> : (
          <div className="table-wrap"><table className="data-table"><thead><tr><th scope="col">Code</th><th scope="col">Generic name</th><th scope="col">Brand</th><th scope="col">Strength</th><th scope="col">Dosage form</th><th scope="col">Unit</th><th scope="col">Status</th></tr></thead><tbody>{query.data.map((medicine) => <tr key={medicine.id}><td>{medicine.code}</td><td>{medicine.generic_name}</td><td>{medicine.brand_name ?? "—"}</td><td>{medicine.strength ?? "—"}</td><td>{medicine.dosage_form ?? "—"}</td><td>{medicine.unit}</td><td><StatusPill tone={medicine.status === "ACTIVE" ? "success" : "warning"}>{medicine.status}</StatusPill></td></tr>)}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}
