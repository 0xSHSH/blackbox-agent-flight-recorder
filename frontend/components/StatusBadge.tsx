export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    success: "bg-ok/15 text-ok",
    resolved: "bg-ok/15 text-ok",
    failure: "bg-danger/15 text-danger",
    running: "bg-warn/15 text-warn",
    investigating: "bg-accent/15 text-accent",
    awaiting_approval: "bg-warn/15 text-warn",
    diagnosed: "bg-accent/15 text-accent",
  };
  const cls = map[status] || "bg-line text-muted";
  return (
    <span className={`badge ${cls}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status.replace(/_/g, " ")}
    </span>
  );
}
