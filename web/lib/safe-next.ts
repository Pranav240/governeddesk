// Only same-site paths: "/documents" yes; "//evil.com", "/\evil.com" or "https://..." no (open redirect).
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return "/documents";
  return next;
}
