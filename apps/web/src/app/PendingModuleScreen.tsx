import { useLocation } from "react-router-dom";

import { PatientBanner } from "./AppShell";
import { Alert, Card } from "../shared/ui";

/** Honest placeholder for permissioned screens delivered in later sub-phases. */
export function PendingModuleScreen({ screenId, title }: { screenId: string; title: string }): React.JSX.Element {
  const location = useLocation();
  const isPatientScreen = screenId === "REC-01";
  return (
    <div className="workspace__grid">
      <div className="workspace__main">
        {isPatientScreen ? <PatientBanner patient={null} /> : null}
        <Alert tone="info" title={`${title} is not enabled in this build`}>
          Your permission grants access to this area, but the screen is delivered with its module.
          No demonstration data is shown.
        </Alert>
        <Card title="Request context" eyebrow={screenId}>
          <p>Current route: {location.pathname}</p>
        </Card>
      </div>
      <aside className="workspace__main" aria-label="Context panel">
        <Card title="Context panel" eyebrow="Audit">
          <p>Patient identity, related orders and history appear here on patient-context screens.</p>
        </Card>
      </aside>
    </div>
  );
}
