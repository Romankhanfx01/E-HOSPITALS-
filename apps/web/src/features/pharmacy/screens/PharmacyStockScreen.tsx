import { useQuery } from "@tanstack/react-query";

import { useApi } from "../../../shared/api/ApiProvider";
import { type ApiClient, ApiError } from "../../../shared/api/client";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Card, EmptyState, Skeleton, StatusPill } from "../../../shared/ui";

interface StockRow {
  batch_no?: string;
  batch_id?: string;
  on_hand?: number;
  quantity_on_hand?: number;
  expiry_date?: string;
  status?: string;
}

type PharmacyStockApi = ApiClient & {
  listPharmacyStock?: () => Promise<StockRow[]>;
};

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") return "Your role does not include access to pharmacy stock.";
  return "Pharmacy stock is temporarily unavailable. Try again or contact your administrator.";
}

export function PharmacyStockScreen(): React.JSX.Element {
  const pharmacyApi: PharmacyStockApi = useApi();
  const query = useQuery({
    queryKey: queryKeys.pharmacy.stock,
    queryFn: () => pharmacyApi.listPharmacyStock?.() ?? Promise.resolve([]),
  });

  return (
    <div className="workspace">
      <header className="workspace__header"><div><p className="workspace__eyebrow">Pharmacy stock</p><h1>Stock on hand</h1></div></header>
      <Card title="Branch stock" eyebrow="PHR-01">
        {query.isPending ? <Skeleton rows={4} /> : query.isError ? <Alert tone="danger" title="Stock could not be loaded">{describe(query.error)}</Alert> : (query.data ?? []).length === 0 ? <EmptyState title="No stock on hand">No batches available for this branch.</EmptyState> : (
          <div className="table-wrap"><table className="data-table"><thead><tr><th scope="col">Batch</th><th scope="col">On hand</th><th scope="col">Expiry</th><th scope="col">Status</th></tr></thead><tbody>{(query.data ?? []).map((row: StockRow, idx: number) => <tr key={idx}><td>{row.batch_no ?? row.batch_id}</td><td>{row.on_hand ?? row.quantity_on_hand}</td><td>{row.expiry_date}</td><td><StatusPill tone={row.status === "AVAILABLE" ? "success" : "warning"}>{row.status}</StatusPill></td></tr>)}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}
