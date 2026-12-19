import type { ReactNode } from "react";

import { Alert } from "../shared/ui";
import { useAuth } from "../shared/auth/AuthProvider";

/** Direct URL access is denied even though the link is already hidden. */
export function PermissionGate({
  permission,
  children,
}: {
  permission: string;
  children: ReactNode;
}): React.JSX.Element {
  const { user } = useAuth();
  const allowed = user?.permissions?.includes(permission) ?? false;
  if (!allowed) {
    return (
      <div className="workspace">
        <Alert tone="danger" title="You do not have access to this area">
          Ask your hospital administrator for the <code>{permission}</code> permission if this is
          part of your role.
        </Alert>
      </div>
    );
  }
  return <>{children}</>;
}
