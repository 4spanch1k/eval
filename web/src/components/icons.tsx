import type { SVGProps } from "react";

export type IconName = "overview" | "runs" | "agents" | "scenarios" | "issues" | "analytics" | "benchmarks" | "regressions" | "settings" | "logout" | "plus" | "search" | "calendar" | "arrow";

const paths: Record<IconName, React.ReactNode> = {
  overview: <><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5M9 21v-7h6v7"/></>,
  runs: <><path d="m14.7 6.3 3-3 3 3-3 3"/><path d="M17.7 3.3 9 12l3 3-7.5 7.5-3-3L9 12"/></>,
  agents: <><circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M3 20c.6-4 2.7-6 6-6s5.4 2 6 6M15 15c3.3 0 5.3 1.7 6 5"/></>,
  scenarios: <><path d="M5 21V4"/><path d="M5 5h11l-1.5 4L16 13H5"/></>,
  issues: <><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></>,
  analytics: <><path d="M5 20V10M12 20V4M19 20v-7"/></>,
  benchmarks: <><path d="M5 4h14v16H5z"/><path d="M8 9h8M8 13h5M8 17h7"/></>,
  regressions: <><path d="M4 7h10a5 5 0 0 1 0 10H8"/><path d="m8 13-4 4 4 4"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/></>,
  logout: <><path d="M10 5H4v14h6M14 8l4 4-4 4M18 12H8"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  search: <><circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 10h18"/></>,
  arrow: <path d="m9 18 6-6-6-6"/>,
};

export function Icon({ name, ...props }: SVGProps<SVGSVGElement> & { name: IconName }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" {...props}>{paths[name]}</svg>;
}
