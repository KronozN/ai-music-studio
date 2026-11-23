const DEFAULT_DESTINATION = "/dashboard";

/** Only same-site paths are allowed as a post-sign-in destination. */
export function safeNext(value: string | null | undefined): string {
  if (!value) return DEFAULT_DESTINATION;
  if (/[\u0000-\u001f]/.test(value)) return DEFAULT_DESTINATION;
  if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return DEFAULT_DESTINATION;
  }
  if (value === "/login" || value.startsWith("/login?") || value.startsWith("/login/")) {
    return DEFAULT_DESTINATION;
  }
  return value;
}