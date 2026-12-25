import { useQuery } from "@tanstack/react-query";

import { useApi } from "../../../shared/api/ApiProvider";
import { type ApiClient, ApiError } from "../../../shared/api/client";
import { queryKeys } from "../../../shared/api/queryClient";
import { Alert, Card, EmptyState, Skeleton, StatusPill } from "../../../shared/ui";

interface SaleRow {
  sale_no?: string;
  sale_id?: string;
  total_amount?: number;
  payment_method?: string;
}

type PharmacyPosApi = ApiClient & {
  listPharmacySales?: () => Promise<SaleRow[]>;
};

function describe(error: unknown): string {
  if (error instanceof ApiError && error.code === "FORBIDDEN") return "Your role does not include access to POS sales.";
  return "Sales list is temporarily unavailable. Try again or contact your administrator.";
}

export function PharmacyPosScreen(): React.JSX.Element {
  const pharmacyApi: PharmacyPosApi = useApi();
  const query = useQuery({
    queryKey: queryKeys.pharmacy.sales,
    queryFn: () => pharmacyApi.listPharmacySales?.() ?? Promise.resolve([]),
  });

  return (
    <div className="workspace">
      <header className="workspace__header"><div><p className="workspace__eyebrow">Point of sale</p><h1>Sales</h1></div></header>
      <Card title="Recent sales" eyebrow="PHR-03">
        {query.isPending ? <Skeleton rows={4} /> : query.isError ? <Alert tone="danger" title="Sales could not be loaded">{describe(query.error)}</Alert> : (query.data ?? []).length === 0 ? <EmptyState title="No sales yet">No sales recorded for this branch.</EmptyState> : (
          <div className="table-wrap"><table className="data-table"><thead><tr><th scope="col">Sale</th><th scope="col">Total</th><th scope="col">Payment</th><th scope="col">Receipt</th></tr></thead><tbody>{(query.data ?? []).map((row: SaleRow, idx: number) => <tr key={idx}><td>{row.sale_no ?? row.sale_id}</td><td>{row.total_amount ?? "—"}</td><td>{row.payment_method ?? "CASH"}</td><td><StatusPill tone="info">INTERIM (ADR-007)</StatusPill></td></tr>)}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}
