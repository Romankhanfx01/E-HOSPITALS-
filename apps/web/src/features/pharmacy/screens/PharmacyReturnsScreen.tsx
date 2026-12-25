import { useQuery } from "@tanstack/react-query";

import { useApi } from "../../../shared/api/ApiProvider";
import { type ApiClient, ApiError } from "../../../shared/api/client";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Card, EmptyState, Skeleton, StatusPill } from "../../../shared/ui";

interface ReturnRow {
  return_id?: string | number;
  quantity?: number;
  resolution?: string;
}

type PharmacyReturnsApi = ApiClient & {
  listPharmacyReturns?: () => Promise<ReturnRow[]>;
};

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") return "Your role does not include access to returns.";
  return "Returns list is temporarily unavailable. Try again or contact your administrator.";
}

export function PharmacyReturnsScreen(): React.JSX.Element {
  const pharmacyApi: PharmacyReturnsApi = useApi();
  const query = useQuery({
    queryKey: queryKeys.pharmacy.returns,
    queryFn: () => pharmacyApi.listPharmacyReturns?.() ?? Promise.resolve([]),
  });

  return (
    <div className="workspace">
      <header className="workspace__header"><div><p className="workspace__eyebrow">Returns</p><h1>Sales returns</h1></div></header>
      <Card title="Quarantine queue" eyebrow="PHR-04">
        {query.isPending ? <Skeleton rows={4} /> : query.isError ? <Alert tone="danger" title="Returns could not be loaded">{describe(query.error)}</Alert> : (query.data ?? []).length === 0 ? <EmptyState title="No returns">No sales returns recorded.</EmptyState> : (
          <div className="table-wrap"><table className="data-table"><thead><tr><th scope="col">Return</th><th scope="col">Quantity</th><th scope="col">Resolution</th></tr></thead><tbody>{(query.data ?? []).map((row: ReturnRow, idx: number) => <tr key={idx}><td>{row.return_id ?? idx}</td><td>{row.quantity}</td><td><StatusPill tone={row.resolution === "RESTOCKED" ? "success" : "warning"}>{row.resolution ?? "PENDING"}</StatusPill></td></tr>)}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}
