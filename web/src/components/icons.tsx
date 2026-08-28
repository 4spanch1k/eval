import type { SVGProps } from "react";

export type IconName = "overview" | "runs" | "agents" | "scenarios" | "issues" | "analytics" | "benchmarks" | "regressions" | "settings" | "logout" | "plus" | "search" | "calendar" | "clock" | "progress" | "view" | "edit" | "trash" | "arrow" | "check" | "fail" | "minus" | "user";

const paths: Record<IconName, React.ReactNode> = {
  overview: <><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5M9 21v-7h6v7"/></>,
  runs: <><rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="m10 8 5.5 4-5.5 4V8Z" fill="currentColor" stroke="none"/><path d="M7.5 2.5v2M16.5 2.5v2"/></>,
  agents: <><rect x="4" y="7" width="16" height="13" rx="4"/><path d="M12 3v4M9 3h6M8.5 16h7"/><circle cx="9.5" cy="12.5" r="1.1" fill="currentColor" stroke="none"/><circle cx="14.5" cy="12.5" r="1.1" fill="currentColor" stroke="none"/></>,
  scenarios: <><path d="M5 21V4"/><path d="M5 5h11l-1.5 4L16 13H5"/></>,
  issues: <><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></>,
  analytics: <><path d="M4 18.5 9 13l4 3 7-8"/><circle cx="4" cy="18.5" r="1.2" fill="currentColor" stroke="none"/><circle cx="9" cy="13" r="1.2" fill="currentColor" stroke="none"/><circle cx="13" cy="16" r="1.2" fill="currentColor" stroke="none"/><circle cx="20" cy="8" r="1.2" fill="currentColor" stroke="none"/></>,
  benchmarks: <><path d="M5 4h14v16H5z"/><path d="M8 9h8M8 13h5M8 17h7"/></>,
  regressions: <><path d="M4 7h10a5 5 0 0 1 0 10H8"/><path d="m8 13-4 4 4 4"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/></>,
  logout: <><path d="M10 5H4v14h6M14 8l4 4-4 4M18 12H8"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  search: <><circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 10h18"/></>,
  clock: <><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5l3 1.8"/></>,
  progress: <><circle cx="12" cy="12" r="7.5" strokeDasharray="3.5 3.5"/><path d="M12 2.5v2"/></>,
  view: <><path d="M2.8 12s3.4-5 9.2-5 9.2 5 9.2 5-3.4 5-9.2 5-9.2-5-9.2-5Z"/><circle cx="12" cy="12" r="2.3"/></>,
  edit: <><path d="m4 16.7-.7 3.9 3.9-.7L18.8 8.3a2.7 2.7 0 0 0-3.8-3.8L4 16.7Z"/><path d="m13.8 6.2 4 4"/></>,
  trash: <><path d="M5 7h14M10 11v5M14 11v5M8 7l.7-3h6.6l.7 3M7 7l.7 14h8.6L17 7"/></>,
  arrow: <path d="m9 18 6-6-6-6"/>,
  check: <><circle cx="12" cy="12" r="8.5"/><path d="m8 12 2.7 2.7L16.5 9"/></>,
  fail: <><circle cx="12" cy="12" r="8.5"/><path d="m9 9 6 6M15 9l-6 6"/></>,
  minus: <><circle cx="12" cy="12" r="8.5"/><path d="M8.5 12h7"/></>,
  user: <><circle cx="12" cy="8.5" r="3.2"/><path d="M5.5 20c.8-3.3 2.9-5 6.5-5s5.7 1.7 6.5 5"/></>,
};

export function Icon({ name, ...props }: SVGProps<SVGSVGElement> & { name: IconName }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" {...props}>{paths[name]}</svg>;
}
