import type { ReactNode } from "react";
import { onLinkClick } from "../lib/router";
import { useTheme } from "../lib/useTheme";
import {
  ApprovalIcon,
  HistoryIcon,
  HomeIcon,
  InboxIcon,
  MoonIcon,
  SignOutIcon,
  SunIcon,
  UsersIcon,
} from "./Icons";

export type Section = "orgs" | "approvals" | "unassigned" | "history" | "users" | string;

function RailItem({
  label,
  icon,
  active = false,
  count,
  alert = false,
  to,
  onClick,
}: {
  label: string;
  icon: ReactNode;
  active?: boolean;
  count?: number;
  alert?: boolean;
  to?: string;
  onClick?: () => void;
}) {
  const content = (
    <>
      <span className="rail-icon">
        {icon}
        {count !== undefined && count > 0 && (
          <span className={`rail-badge${alert ? " alert" : ""}`}>{count > 99 ? "99+" : count}</span>
        )}
      </span>
      <span className="rail-label">{label}</span>
    </>
  );
  const cls = `rail-item${active ? " active" : ""}`;

  return to ? (
    <a href={to} className={cls} title={label} aria-current={active ? "page" : undefined} onClick={onLinkClick(to)}>
      {content}
    </a>
  ) : (
    <button type="button" className={cls} title={label} onClick={onClick}>
      {content}
    </button>
  );
}

export function Sidebar({
  section,
  isSuper,
  pendingCount,
  unassignedCount,
  expanded,
  onSignOut,
}: {
  section: Section;
  isSuper: boolean;
  pendingCount: number;
  unassignedCount: number;
  expanded: boolean;
  onSignOut: () => void;
}) {
  const { theme, toggle } = useTheme();

  return (
    <aside className={`sidebar${expanded ? " expanded" : ""}`}>
      <a href="/" className="sidebar-logo" title="ACR-Win" onClick={onLinkClick("/")}>
        <span className="logo-mark">A</span>
        <span className="rail-label logo-text">ACR-Win</span>
      </a>

      <nav className="rail-group">
        <RailItem to="/" label="Organisations" icon={<HomeIcon />} active={section === "orgs"} />
        {isSuper && (
          <RailItem
            to="/approvals"
            label="Approvals"
            icon={<ApprovalIcon />}
            active={section === "approvals"}
            count={pendingCount}
            alert
          />
        )}
        {isSuper && (
          <RailItem
            to="/unassigned"
            label="Unassigned"
            icon={<InboxIcon />}
            active={section === "unassigned"}
            count={unassignedCount}
          />
        )}
        <RailItem to="/history" label="History" icon={<HistoryIcon />} active={section === "history"} />
        {isSuper && <RailItem to="/users" label="Users" icon={<UsersIcon />} active={section === "users"} />}
      </nav>

      <div className="rail-group rail-bottom">
        <RailItem
          label={theme === "dark" ? "Light theme" : "Dark theme"}
          icon={theme === "dark" ? <SunIcon /> : <MoonIcon />}
          onClick={toggle}
        />
        <RailItem label="Sign out" icon={<SignOutIcon />} onClick={onSignOut} />
      </div>
    </aside>
  );
}
