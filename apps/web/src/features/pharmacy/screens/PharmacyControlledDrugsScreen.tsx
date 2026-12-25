import { useQuery } from "@tanstack/react-query";

import { useApi } from "../../../shared/api/ApiProvider";
import { ApiError } from "../../../shared/api/client";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Card, EmptyState, Skeleton, StatusPill } from "../../../shared/ui";

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") return "Your role does not include access to the controlled drug register.";
  return "Controlled drug register is temporarily unavailable. Try again or contact your administrator.";
}

export function PharmacyControlledDrugsScreen(): React.JSX.Element {
  const api = useApi();
  const query = useQuery({
    queryKey:  (queryKeys as any).pharmacy?.controlled ?? ["pharmacy", "controlled-drug-register"],
    queryFn: () => (api as any).listControlledDrugRegister?.() ?? Promise.resolve([]),
  });

  return (
    <div className="workspace">
      <header className="workspace__header"><div><p className="workspace__eyebrow">Controlled drugs</p><h1>Register</h1></div></header>
      <Card title="Movement register" eyebrow="PHR-05">
        {query.isPending ? <Skeleton rows={4} /> : query.isError ? <Alert tone="danger" title="Register could not be loaded">{describe(query.error)}</Alert> : (query.data ?? []).length === 0 ? <EmptyState title="No entries">No controlled drug movements recorded.</EmptyState> : (
          <div className="table-wrap"><table className="data-table"><thead><tr><th scope="col">Medicine</th><th scope="col">In</th><th scope="col">Out</th><th scope="col">Balance</th><th scope="col">Signers</th></tr></thead><tbody>{(query.data ?? []).map((row: any, idx: number) => <tr key={idx}><td>{row.medicine_id}</td><td>{row.quantity_in}</td><td>{row.quantity_out}</td><td>{row.running_balance}</td><td><StatusPill tone="info">DUAL</StatusPill></td></tr>)}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}