import { useQuery } from "@tanstack/react-query";

import { useApi } from "../../../shared/api/ApiProvider";
import { type ApiClient, ApiError } from "../../../shared/api/client";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Card, EmptyState, Skeleton, StatusPill } from "../../../shared/ui";

interface DispensingRow {
  prescription_id?: string;
  id?: string;
  patient_name?: string;
  status?: string;
}

type PharmacyDispensingApi = ApiClient & {
  listDispensingQueue?: () => Promise<DispensingRow[]>;
};

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") return "Your role does not include access to dispensing.";
  return "Dispensing queue is temporarily unavailable. Try again or contact your administrator.";
}

export function PharmacyDispensingScreen(): React.JSX.Element {
  const pharmacyApi: PharmacyDispensingApi = useApi();
  const query = useQuery({
    queryKey: queryKeys.pharmacy.dispensingQueue,
    queryFn: () => pharmacyApi.listDispensingQueue?.() ?? Promise.resolve([]),
  });

  return (
    <div className="workspace">
      <header className="workspace__header"><div><p className="workspace__eyebrow">Dispensing queue</p><h1>Pending prescriptions</h1></div></header>
      <Card title="Queue" eyebrow="PHR-02">
        {query.isPending ? <Skeleton rows={4} /> : query.isError ? <Alert tone="danger" title="Queue could not be loaded">{describe(query.error)}</Alert> : (query.data ?? []).length === 0 ? <EmptyState title="No pending prescriptions">All prescriptions dispensed.</EmptyState> : (
          <div className="table-wrap"><table className="data-table"><thead><tr><th scope="col">Prescription</th><th scope="col">Patient</th><th scope="col">Status</th></tr></thead><tbody>{(query.data ?? []).map((row: DispensingRow, idx: number) => <tr key={idx}><td>{row.prescription_id ?? row.id}</td><td>{row.patient_name ?? "—"}</td><td><StatusPill tone="info">{row.status ?? "PENDING"}</StatusPill></td></tr>)}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}
