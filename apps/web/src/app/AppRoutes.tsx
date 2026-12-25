import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import type { ReactNode } from "react";

import { useAuth } from "../shared/auth/AuthProvider";
import { Alert, Spinner } from "../shared/ui";
import { DashboardScreen } from "../features/dashboard/screens/DashboardScreen";
import { ChangePasswordScreen } from "../features/identity/screens/ChangePasswordScreen";
import { LoginScreen } from "../features/identity/screens/LoginScreen";
import { PatientProfileScreen } from "../features/patient/screens/PatientProfileScreen";
import { PatientRegistrationScreen } from "../features/patient/screens/PatientRegistrationScreen";
import { PatientSearchScreen } from "../features/patient/screens/PatientSearchScreen";
import { AppointmentCalendarScreen } from "../features/reception/screens/AppointmentCalendarScreen";
import { OrderComposerScreen } from "../features/orders/screens/OrderComposerScreen";
import { MedicineCatalogueScreen } from "../features/medicine/screens/MedicineCatalogueScreen";
import { PharmacyStockScreen } from "../features/pharmacy/screens/PharmacyStockScreen";
import { PharmacyDispensingScreen } from "../features/pharmacy/screens/PharmacyDispensingScreen";
import { PharmacyPosScreen } from "../features/pharmacy/screens/PharmacyPosScreen";
import { PharmacyReturnsScreen } from "../features/pharmacy/screens/PharmacyReturnsScreen";
import { PharmacyControlledDrugsScreen } from "../features/pharmacy/screens/PharmacyControlledDrugsScreen";
import { VisitScreen } from "../features/reception/screens/VisitScreen";
import { ConsultationScreen } from "../features/clinical/screens/ConsultationScreen";
import { PrescriptionScreen } from "../features/clinical/screens/PrescriptionScreen";

import { AppShell, PatientBanner } from "./AppShell";
import { PermissionGate } from "./PermissionGate";
import { PendingModuleScreen } from "./PendingModuleScreen";

function RequireAuth({ children }: { children: ReactNode }): React.JSX.Element {
  const { status, user } = useAuth();
  const location = useLocation();
  if (status === "loading") return <Spinner label="Restoring session" />;
  if (status !== "authenticated") return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (user?.must_change_password && location.pathname !== "/change-password") {
    return <Navigate to="/change-password" replace />;
  }
  return <>{children}</>;
}

function LoginRoute(): React.JSX.Element {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "authenticated") {
    const from = (location.state as { from?: string } | null)?.from ?? "/dashboard";
    return <Navigate to={from} replace />;
  }
  return <LoginScreen />;
}

function ForbiddenRoute(): React.JSX.Element {
  return (
    <div className="workspace">
      <Alert tone="danger" title="This screen is outside your permission scope">
        Return to the dashboard or ask your administrator for access.
      </Alert>
    </div>
  );
}

/** Every route is permission-gated in the UI; the API independently enforces it. */
export function AppRoutes(): React.JSX.Element {
  return (
    <Routes>
      <Route path="/login" element={<LoginRoute />} />
      <Route
        path="/change-password"
        element={<RequireAuth><ChangePasswordScreen /></RequireAuth>}
      />
      <Route
        path="/"
        element={<RequireAuth><AppShell><Outlet /></AppShell></RequireAuth>}
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<DashboardScreen />} />
        <Route
          path="patients"
          element={
            <PermissionGate permission="patient:read">
              <>
                <PatientBanner patient={null} />
                <PatientSearchScreen />
              </>
            </PermissionGate>
          }
        />
        <Route
          path="patients/new"
          element={
            <PermissionGate permission="patient:write">
              <PatientRegistrationScreen />
            </PermissionGate>
          }
        />
        <Route
          path="patients/:patientId"
          element={
            <PermissionGate permission="patient:read">
              <PatientProfileScreen />
            </PermissionGate>
          }
        />
        <Route
          path="medicines"
          element={<PermissionGate permission="medicine:read"><MedicineCatalogueScreen /></PermissionGate>}
        />
        <Route
          path="pharmacy/stock"
          element={<PermissionGate permission="pharmacy:stock_read"><PharmacyStockScreen /></PermissionGate>}
        />
        <Route
          path="pharmacy/dispensing"
          element={<PermissionGate permission="pharmacy:dispense_read"><PharmacyDispensingScreen /></PermissionGate>}
        />
        <Route
          path="pharmacy/pos"
          element={<PermissionGate permission="pharmacy:sale_manage"><PharmacyPosScreen /></PermissionGate>}
        />
        <Route
          path="pharmacy/returns"
          element={<PermissionGate permission="pharmacy:return_read"><PharmacyReturnsScreen /></PermissionGate>}
        />
        <Route
          path="pharmacy/controlled"
          element={<PermissionGate permission="pharmacy:controlled_read"><PharmacyControlledDrugsScreen /></PermissionGate>}
        />
        <Route
          path="appointments"
          element={
            <PermissionGate permission="reception:appointment_manage">
              <AppointmentCalendarScreen />
            </PermissionGate>
          }
        />
        <Route
          path="orders/new"
          element={<PermissionGate permission="order:create"><OrderComposerScreen /></PermissionGate>}
        />
        <Route
          path="patients/:patientId/orders/new"
          element={<PermissionGate permission="order:create"><OrderComposerScreen /></PermissionGate>}
        />
        <Route
          path="visits/new"
          element={
            <PermissionGate permission="reception:visit_manage">
              <VisitScreen />
            </PermissionGate>
          }
        />
        <Route
          path="patients/:patientId/visits/new"
          element={
            <PermissionGate permission="reception:visit_manage">
              <VisitScreen />
            </PermissionGate>
          }
        />
        <Route
          path="consultations/new"
          element={
            <PermissionGate permission="clinical:consultation_manage">
              <ConsultationScreen />
            </PermissionGate>
          }
        />
        <Route
          path="visits/:visitId/consultations/new"
          element={
            <PermissionGate permission="clinical:consultation_manage">
              <ConsultationScreen />
            </PermissionGate>
          }
        />
        <Route
          path="consultations/:consultationId/prescriptions/new"
          element={
            <PermissionGate permission="clinical:prescription_create">
              <PrescriptionScreen />
            </PermissionGate>
          }
        />
        <Route
          path="administration"
          element={
            <PermissionGate permission="organization:read">
              <PendingModuleScreen screenId="ADM-01" title="Administration" />
            </PermissionGate>
          }
        />
        <Route
          path="users"
          element={
            <PermissionGate permission="user:manage">
              <PendingModuleScreen screenId="SEC-01" title="Users and roles" />
            </PermissionGate>
          }
        />
        <Route path="forbidden" element={<ForbiddenRoute />} />
        <Route
          path="*"
          element={
            <Alert tone="info" title="Screen not found">
              This address is not part of the current build. Use the navigation or return to the dashboard.
            </Alert>
          }
        />
      </Route>
    </Routes>
  );
}
