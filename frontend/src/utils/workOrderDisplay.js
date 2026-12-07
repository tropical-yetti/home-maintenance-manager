// Work type pill, per the DS mockups: corrective work (something broke) is called
// out in the soft-warning color; preventive and upgrade stay neutral.
export function workTypeBadgeClass(workType) {
  return workType === "corrective" ? "status-badge status-due_soon" : "badge-neutral";
}

export function workTypeLabel(workType) {
  return workType ? workType.charAt(0).toUpperCase() + workType.slice(1) : "";
}
