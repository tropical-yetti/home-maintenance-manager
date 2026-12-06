const STATUS_BADGE_CLASSES = {
  active: "status-ok",
  in_maintenance: "status-due_soon",
  retired: "status-unscheduled",
};

export function statusBadgeClass(status) {
  return STATUS_BADGE_CLASSES[status] || "status-unscheduled";
}

export function statusLabel(status) {
  return status === "in_maintenance" ? "In maintenance" : status === "retired" ? "Retired" : "Active";
}

export function categoryLabel(category) {
  return (category || "").replace("_", " ");
}

export const WARRANTY_SOON_DAYS = 90;

// Upcoming only (today through +90 days): an already-expired warranty isn't "expiring soon".
export function isWarrantyExpiringSoon(isoDate, today = new Date()) {
  if (!isoDate) return false;
  const start = new Date(today);
  start.setHours(0, 0, 0, 0);
  const cutoff = new Date(start);
  cutoff.setDate(cutoff.getDate() + WARRANTY_SOON_DAYS);
  const expiry = new Date(`${isoDate}T00:00:00`);
  return expiry >= start && expiry <= cutoff;
}
