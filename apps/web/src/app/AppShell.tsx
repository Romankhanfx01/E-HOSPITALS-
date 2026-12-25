import { Bell, HelpCircle, LogOut, Moon, Monitor, Sun } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../shared/auth/AuthProvider";
import { applyTheme, readTheme, type ThemePreference } from "../shared/lib/theme";
import { shortId } from "../shared/lib/format";
import { Alert, Button } from "../shared/ui";

import { findNavItem, visibleNavItems } from "./navigation";

function ThemeToggle(): React.JSX.Element {
  const [preference, setPreference] = useState<ThemePreference>(readTheme);
  useEffect(() => applyTheme(preference), [preference]);
  const options: { value: ThemePreference; label: string; icon: ReactNode }[] = [
    { value: "light", label: "Light theme", icon: <Sun size={15} aria-hidden="true" /> },
    { value: "dark", label: "Dark theme", icon: <Moon size={15} aria-hidden="true" /> },
    { value: "system", label: "System theme", icon: <Monitor size={15} aria-hidden="true" /> },
  ];
  return (
    <div className="theme-toggle" role="group" aria-label="Colour theme">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-label={option.label}
          aria-pressed={preference === option.value}
          onClick={() => setPreference(option.value)}
        >
          {option.icon}
        </button>
      ))}
    </div>
  );
}

/** Global shell: top bar, role-filtered sidebar, workspace, context and footer. */
export function AppShell({ children }: { children: ReactNode }): React.JSX.Element {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const navItems = visibleNavItems(user?.permissions ?? []);
  const current = findNavItem(location.pathname);
  const [search, setSearch] = useState("");

  function onSearch(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!navItems.some((item) => item.id === "REC-01")) return;
    navigate(`/patients?q=${encodeURIComponent(search.trim())}`);
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar__brand">
          <span className="auth-card__mark" aria-hidden="true">EH</span>
          <span>E-Hospital</span>
        </div>
        <div className="topbar__context">
          Hospital {shortId(user?.hospital_id ?? "")} · Branch {shortId(user?.branch_id ?? "")}
          {user?.departments?.length ? ` · ${user.departments.join(", ")}` : ""}
        </div>
        <div className="topbar__spacer" />
        <form className="topbar__search" onSubmit={onSearch} role="search">
          <input
            className="ui-input"
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search patient by MRN, name or CNIC"
            aria-label="Global patient search"
          />
        </form>
        <ThemeToggle />
        <button type="button" className="ui-button ui-button--ghost" aria-label="Notifications">
          <Bell size={18} aria-hidden="true" />
        </button>
        <button type="button" className="ui-button ui-button--ghost" aria-label="Help">
          <HelpCircle size={18} aria-hidden="true" />
        </button>
        <div className="topbar__user">
          <span className="topbar__avatar" aria-hidden="true">
            {(user?.full_name ?? "U").slice(0, 1).toUpperCase()}
          </span>
          <span>
            <strong>{user?.full_name ?? "Staff user"}</strong>
            <small>
              {user?.roles?.join(", ") || "No role"}
              {user?.departments?.length ? ` · ${user.departments[0]}` : ""}
            </small>
          </span>
          <Button variant="ghost" onClick={() => void logout()} icon={<LogOut size={16} />}>
            Sign out
          </Button>
        </div>
      </header>

      <div className="shell__body">
        <nav className="sidebar" aria-label="Main navigation">
          <p className="sidebar__caption">Modules</p>
          <ul className="sidebar__list">
            {navItems.map((item) => (
              <li key={item.id}>
                <NavLink to={item.to} className="sidebar__link" aria-label={item.label}>
                  {item.icon}
                  <span>{item.label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <main className="workspace" id="main-content">
          <header className="workspace__header">
            <div>
              <p className="ui-card__eyebrow">{current?.id ?? "E-HOSPITAL"} / {current?.label ?? "Workspace"}</p>
              <h1>{current?.label ?? "Workspace"}</h1>
              <p>Signed in as {user?.username ?? "—"}. Times shown in Asia/Karachi.</p>
            </div>
          </header>
          {children}
        </main>
      </div>

      <footer className="footer">
        <span>Session active · {user?.roles?.join(", ") || "No role"}</span>
        <span>Build {import.meta.env.VITE_APP_VERSION ?? "0.5.0"}</span>
        <span>Support: IT helpdesk · Do not enter real patient data in this build</span>
      </footer>
    </div>
  );
}

/** Patient identity banner used by patient-context screens (minimum necessary data). */
export function PatientBanner({
  patient,
}: {
  patient: { mrn: string; name: string; age: string; sex: string; alerts?: string[] } | null;
}): React.JSX.Element {
  if (!patient) {
    return (
      <Alert tone="info" title="No patient in context">
        Search for a patient before starting a clinical or billing workflow.
      </Alert>
    );
  }
  return (
    <div className="patient-banner" aria-label="Patient identity">
      <div><span>MRN</span><strong>{patient.mrn}</strong></div>
      <div><span>Name</span><strong>{patient.name}</strong></div>
      <div><span>Age / sex</span><strong>{patient.age} · {patient.sex}</strong></div>
      <div><span>Safety alerts</span><strong>{patient.alerts?.join(", ") || "None recorded"}</strong></div>
    </div>
  );
}
