export function fmtDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function fmtDateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function fromNow(value) {
  if (!value) return "—";
  const date = new Date(value);
  const diff = Date.now() - date.getTime();
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  return fmtDate(value);
}

export function daysUntil(value) {
  if (!value) return null;
  const due = new Date(value);
  const today = new Date();
  due.setHours(0, 0, 0, 0);
  today.setHours(0, 0, 0, 0);
  return Math.round((due - today) / 86400000);
}

export function initials(name = "") {
  return name
    .split(" ")
    .filter(Boolean)
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

export const ROLE_LABELS = {
  admin: "Admin",
  project_manager: "Project Manager",
  team_member: "Team Member",
  sponsor: "Sponsor",
};

export const STATUS_TONE = {
  todo: "slate",
  in_progress: "blue",
  blocked: "amber",
  done: "green",
  pending: "amber",
  edited: "blue",
  approved: "green",
  rejected: "red",
  failed: "red",
  superseded: "slate",
  analyzed: "green",
  uploaded: "blue",
  processing: "amber",
  open: "amber",
  mitigated: "green",
  accepted: "blue",
  closed: "slate",
  proposed: "amber",
  healthy: "green",
  on_track: "green",
  at_risk: "amber",
  critical: "red",
  unknown: "slate",
  matched: "green",
  uncertain: "amber",
  unmatched: "slate",
  live: "green",
  mock: "amber",
  disabled: "slate",
  not_configured: "slate",
  error: "red",
  connected: "green",
  high: "red",
  medium: "amber",
  low: "slate",
};

export function titleize(value = "") {
  return value.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

export function money() {
  return "—";
}
