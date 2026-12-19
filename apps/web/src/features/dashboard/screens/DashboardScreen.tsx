// @screen DASH-01 — role dashboard skeleton with permission-filtered cards.
import { Link } from "react-router-dom";

import { useAuth } from "../../../shared/auth/AuthProvider";
import { formatDate, formatTime } from "../../../shared/lib/format";
import { Alert, Card, EmptyState, Skeleton, StatusPill } from "../../../shared/ui";

export function DashboardScreen(): React.JSX.Element {
  const { user, status } = useAuth();
  if (status === "loading") return <Skeleton rows={6} />;

  const permissions = user?.permissions ?? [];
  const cards = [
    {
      label: "Assigned work queue",
      permission: "patient:read",
      to: "/patients",
      note: "Opens the patient registry",
    },
    {
      label: "Organization setup",
      permission: "organization:read",
      to: "/administration",
      note: "Hospital profile, staff and prices",
    },
    {
      label: "Users and roles",
      permission: "user:manage",
      to: "/users",
      note: "Accounts and permission matrix",
    },
  ].filter((card) => permissions.includes(card.permission));

  return (
    <div className="workspace__grid">
      <div className="workspace__main">
        <Alert tone="info" title="Foundation build">
          Work queues are introduced with their modules. Counts are not shown until the source
          service exists, so nothing here is estimated.
        </Alert>

        {cards.length ? (
          <section className="kpi-grid" aria-label="Available work areas">
            {cards.map((card) => (
              <Card key={card.label} className="kpi">
                <p className="kpi__label">{card.label}</p>
                <p className="kpi__value" aria-label="No count available">—</p>
                <p className="kpi__note">{card.note}</p>
                <Link to={card.to}>Open area</Link>
              </Card>
            ))}
          </section>
        ) : (
          <EmptyState title="No work areas assigned">
            Your role does not grant access to a work queue in this build.
          </EmptyState>
        )}

        <Card title="Worklist" eyebrow="Today" action={<StatusPill tone="neutral">No source connected</StatusPill>}>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Work items assigned to you</caption>
              <thead>
                <tr>
                  <th scope="col">Status</th>
                  <th scope="col">Patient / MRN</th>
                  <th scope="col">Time</th>
                  <th scope="col">Owner</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td colSpan={5}>
                    <EmptyState title="No work items">
                      Items appear here when the corresponding module is released.
                    </EmptyState>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <aside className="workspace__main" aria-label="Context panel">
        <Card title="Alerts and approvals" eyebrow="Context">
          <EmptyState title="Nothing needs attention">Critical alerts are never hidden.</EmptyState>
        </Card>
        <Card title="Recent activity" eyebrow="Audit">
          <EmptyState title="No recent activity">Actions are recorded in the audit log.</EmptyState>
        </Card>
        <Card title="Date and branch" eyebrow="Session">
          <p>{formatDate(new Date())} · {formatTime(new Date())}</p>
          <p className="auth-card__lede">Display timezone Asia/Karachi. Times are stored in UTC.</p>
        </Card>
      </aside>
    </div>
  );
}
