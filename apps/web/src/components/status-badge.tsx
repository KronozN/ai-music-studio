const styles: Record<string, string> = {
  APPROVED: "bg-emerald-400/10 text-emerald-300",
  PENDING_REVIEW: "bg-amber-400/10 text-amber-300",
  PENDING: "bg-neutral-800 text-neutral-300",
  REJECTED: "bg-red-400/10 text-red-300",
  EXPIRED: "bg-red-400/10 text-red-300",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-1 text-xs ${
        styles[status] ?? "bg-neutral-800 text-neutral-300"
      }`}
    >
      {status.replace("_", " ")}
    </span>
  );
}