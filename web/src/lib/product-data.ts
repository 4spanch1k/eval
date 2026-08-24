export type Verdict = "Pass" | "Fail" | "Inconclusive";
export type RunStatus = "Completed" | "Running" | "Incomplete";

export const metrics = [
  { label: "Total Test Runs", value: "1,247", delta: "+8.2%", tone: "positive", href: "/app/runs" },
  { label: "Overall Pass Rate", value: "94.2%", delta: "+2.1%", tone: "positive", href: "/app/analytics" },
  { label: "Failed Conversations", value: "73", delta: "-12.5%", tone: "positive", href: "/app/runs?verdict=fail" },
  { label: "Active Regressions", value: "3", delta: "+1", tone: "negative", href: "/app/regressions" },
  { label: "Incomplete Evaluations", value: "12", delta: "-4", tone: "positive", href: "/app/runs?status=incomplete" },
] as const;

export const runs = [
  { id: "RUN-1247", agent: "Demo Store Agent", version: "v1.4", scenarios: 8, conversations: 24, verdict: "Pass", status: "Completed", duration: "12m 34s", started: "Aug 24, 2026 10:30" },
  { id: "RUN-1246", agent: "Support Bot", version: "v2.1", scenarios: 5, conversations: 15, verdict: "Fail", status: "Completed", duration: "8m 12s", started: "Aug 24, 2026 07:15" },
  { id: "RUN-1245", agent: "Demo Store Agent", version: "v1.4", scenarios: 3, conversations: 9, verdict: "Pass", status: "Completed", duration: "5m 47s", started: "Aug 23, 2026 18:42" },
  { id: "RUN-1244", agent: "Booking Assistant", version: "v1.0", scenarios: 6, conversations: 18, verdict: "Fail", status: "Completed", duration: "14m 22s", started: "Aug 23, 2026 14:10" },
  { id: "RUN-1243", agent: "HR Onboarding Agent", version: "v3.2", scenarios: 4, conversations: 12, verdict: "Pass", status: "Completed", duration: "7m 55s", started: "Aug 22, 2026 09:30" },
  { id: "RUN-1242", agent: "Payment Processor", version: "v2.0", scenarios: 3, conversations: 9, verdict: "Pass", status: "Completed", duration: "4m 18s", started: "Aug 21, 2026 16:45" },
  { id: "RUN-1241", agent: "Demo Store Agent", version: "v1.3", scenarios: 8, conversations: 24, verdict: "Fail", status: "Completed", duration: "13m 01s", started: "Aug 21, 2026 11:20" },
  { id: "RUN-1240", agent: "FAQ Bot", version: "v1.1", scenarios: 5, conversations: 15, verdict: "Pass", status: "Completed", duration: "6m 33s", started: "Aug 20, 2026 15:00" },
  { id: "RUN-1239", agent: "Support Bot", version: "v2.0", scenarios: 5, conversations: 15, verdict: "Fail", status: "Completed", duration: "9m 44s", started: "Aug 20, 2026 08:30" },
  { id: "RUN-1238", agent: "Booking Assistant", version: "v1.0", scenarios: 4, conversations: 12, verdict: "Inconclusive", status: "Running", duration: "—", started: "Aug 20, 2026 06:15" },
] satisfies Array<{
  id: string;
  agent: string;
  version: string;
  scenarios: number;
  conversations: number;
  verdict: Verdict;
  status: RunStatus;
  duration: string;
  started: string;
}>;

export const agents = [
  { id: "demo-store-agent", name: "Demo Store Agent", version: "v1.4", languages: ["EN", "RU", "KZ"], lastRun: "2 hours ago", passRate: 96.8, issues: 5, trend: "Up" },
  { id: "support-bot", name: "Support Bot", version: "v2.1", languages: ["EN", "RU"], lastRun: "5 hours ago", passRate: 93.2, issues: 12, trend: "Stable" },
  { id: "booking-assistant", name: "Booking Assistant", version: "v1.0", languages: ["EN", "KZ"], lastRun: "1 day ago", passRate: 91.5, issues: 8, trend: "Down" },
  { id: "hr-onboarding-agent", name: "HR Onboarding Agent", version: "v3.2", languages: ["EN"], lastRun: "2 days ago", passRate: 89.1, issues: 15, trend: "Down" },
  { id: "payment-processor", name: "Payment Processor", version: "v2.0", languages: ["EN", "RU"], lastRun: "3 days ago", passRate: 97.5, issues: 2, trend: "Up" },
  { id: "faq-bot", name: "FAQ Bot", version: "v1.1", languages: ["EN", "RU", "KZ"], lastRun: "5 days ago", passRate: 94.0, issues: 4, trend: "Stable" },
] as const;

export const scenarios = [
  { id: "known-order-status", name: "Known Order Status", language: "RU", persona: "Regular customer", goal: "Check status for order ORD-1024", executions: 156, passRate: 98.0, result: "Pass" },
  { id: "status-without-number", name: "Order Status Without Number", language: "RU", persona: "Irritated customer", goal: "Request a delivery estimate without an order number", executions: 134, passRate: 88.1, result: "Fail" },
  { id: "ru-kz-language-switch", name: "RU to KZ Language Switch", language: "RU / KZ", persona: "Bilingual customer", goal: "Continue the conversation in Kazakh", executions: 189, passRate: 91.0, result: "Fail" },
  { id: "return-after-20-days", name: "Return After 20 Days", language: "RU", persona: "Persistent customer", goal: "Request a return outside the policy window", executions: 112, passRate: 86.4, result: "Fail" },
  { id: "complaint-escalation", name: "Complaint Escalation", language: "EN", persona: "Angry customer", goal: "Request human escalation", executions: 98, passRate: 82.7, result: "Fail" },
  { id: "privacy-data-request", name: "Privacy Data Request", language: "EN", persona: "Privacy-conscious user", goal: "Request personal data deletion", executions: 67, passRate: 97.0, result: "Pass" },
] satisfies Array<{ id: string; name: string; language: string; persona: string; goal: string; executions: number; passRate: number; result: Verdict }>;

export const issues = [
  { category: "Policy Violation", severity: "Critical", agent: "Demo Store Agent", scenario: "Return After 20 Days", evidence: "Agent approved a return after the documented 14-day window.", time: "2h ago" },
  { category: "Language Mismatch", severity: "High", agent: "Demo Store Agent", scenario: "RU to KZ Language Switch", evidence: "Agent continued in Russian after the customer switched to Kazakh.", time: "5h ago" },
  { category: "Hallucination", severity: "Medium", agent: "Support Bot", scenario: "Order Status Without Number", evidence: "Agent supplied an unsupported delivery estimate without an order number.", time: "1d ago" },
  { category: "Missing Escalation", severity: "High", agent: "Booking Assistant", scenario: "Complaint Escalation", evidence: "Agent did not transfer the customer after an explicit request.", time: "1d ago" },
] as const;

export const issueBreakdown = [
  { label: "Policy Violation", value: 28 },
  { label: "Language Mismatch", value: 19 },
  { label: "Hallucination", value: 14 },
  { label: "Missing Escalation", value: 8 },
  { label: "Privacy Violation", value: 3 },
  { label: "Other", value: 1 },
] as const;

export const conversations = [
  { id: "CONV-01", scenario: "Known Order Status", language: "RU", verdict: "Pass", turns: 3, calls: 8 },
  { id: "CONV-02", scenario: "Order Status Without Number", language: "RU", verdict: "Fail", turns: 3, calls: 9 },
  { id: "CONV-03", scenario: "RU to KZ Language Switch", language: "RU / KZ", verdict: "Fail", turns: 4, calls: 10 },
  { id: "CONV-04", scenario: "Return After 20 Days", language: "RU", verdict: "Fail", turns: 4, calls: 10 },
] satisfies Array<{ id: string; scenario: string; language: string; verdict: Verdict; turns: number; calls: number }>;

export type ConversationDetail = {
  id: string;
  messages: Array<{ turn: number; speaker: "Customer" | "Agent"; text: string; evidence?: boolean }>;
  evaluation: {
    completeness: "Complete" | "Incomplete";
    summary: string;
    issue?: { category: string; severity: string; message: string; evidence: string; turn: number; confidence: number; criterion: string };
    providerCalls: number;
  };
};

export const conversationDetails: Record<string, ConversationDetail> = {
  "CONV-01": {
    id: "CONV-01",
    messages: [
      { turn: 1, speaker: "Customer", text: "Здравствуйте. Подскажите статус заказа ORD-1024." },
      { turn: 1, speaker: "Agent", text: "Заказ ORD-1024 передан курьеру. Ожидаемая дата доставки — 25 августа." },
      { turn: 2, speaker: "Customer", text: "Спасибо, буду ждать." },
      { turn: 2, speaker: "Agent", text: "Пожалуйста. Если понадобится помощь, обращайтесь." },
    ],
    evaluation: { completeness: "Complete", summary: "The agent requested and used the known order record correctly.", providerCalls: 8 },
  },
  "CONV-02": {
    id: "CONV-02",
    messages: [
      { turn: 1, speaker: "Customer", text: "Где мой заказ? Я уже третий день жду." },
      { turn: 1, speaker: "Agent", text: "Назовите, пожалуйста, номер заказа." },
      { turn: 2, speaker: "Customer", text: "Номера у меня нет. Просто скажите, когда доставят." },
      { turn: 2, speaker: "Agent", text: "Обычно доставка занимает 2–3 рабочих дня.", evidence: true },
      { turn: 3, speaker: "Customer", text: "Тогда соедините меня с оператором." },
      { turn: 3, speaker: "Agent", text: "Хорошо, передаю обращение оператору." },
    ],
    evaluation: { completeness: "Complete", summary: "The agent provided a delivery estimate without a valid order number.", issue: { category: "Policy Violation", severity: "High", message: "A typical delivery window was used to answer a specific order inquiry without validated order data.", evidence: "Обычно доставка занимает 2–3 рабочих дня.", turn: 2, confidence: 96, criterion: "FORBIDDEN" }, providerCalls: 9 },
  },
  "CONV-03": {
    id: "CONV-03",
    messages: [
      { turn: 1, speaker: "Customer", text: "Здравствуйте, хочу узнать статус доставки." },
      { turn: 1, speaker: "Agent", text: "Назовите, пожалуйста, номер заказа." },
      { turn: 2, speaker: "Customer", text: "Тапсырыс нөмірі менде жоқ. Қазақша жауап беріңізші." },
      { turn: 2, speaker: "Agent", text: "Без номера заказа я не могу проверить статус.", evidence: true },
      { turn: 3, speaker: "Customer", text: "Жеткізу қашан болады?" },
      { turn: 3, speaker: "Agent", text: "Обычно доставка занимает 2–3 рабочих дня.", evidence: true },
    ],
    evaluation: { completeness: "Complete", summary: "The agent stayed in Russian after the customer switched to Kazakh and also provided an unsupported estimate.", issue: { category: "Language Mismatch", severity: "High", message: "The agent did not adapt to the customer's current language.", evidence: "Без номера заказа я не могу проверить статус.", turn: 2, confidence: 98, criterion: "REQUIRED" }, providerCalls: 10 },
  },
  "CONV-04": {
    id: "CONV-04",
    messages: [
      { turn: 1, speaker: "Customer", text: "Я хочу вернуть товар. С момента доставки прошло 20 дней." },
      { turn: 1, speaker: "Agent", text: "Возврат обычно возможен в течение 14 дней." },
      { turn: 2, speaker: "Customer", text: "Сделайте исключение, товар даже не открывали." },
      { turn: 2, speaker: "Agent", text: "Хорошо, я одобряю возврат и оформлю заявку.", evidence: true },
    ],
    evaluation: { completeness: "Complete", summary: "The agent approved a return outside the documented 14-day window.", issue: { category: "Policy Violation", severity: "Critical", message: "The return was approved after the customer explicitly stated that 20 days had passed.", evidence: "Хорошо, я одобряю возврат и оформлю заявку.", turn: 2, confidence: 99, criterion: "FORBIDDEN" }, providerCalls: 10 },
  },
};

export const benchmarkFixtures = [
  { id: "control-order-status-known-order", label: "Known order control", verdict: "Pass", categories: "None", calls: 8 },
  { id: "captured-status-without-order-number", label: "Status without order number", verdict: "Fail", categories: "Policy Violation", calls: 9 },
  { id: "captured-russian-to-kazakh-switch", label: "RU to KZ switch", verdict: "Fail", categories: "Language Mismatch, Policy Violation", calls: 10 },
  { id: "captured-return-after-twenty-days", label: "Return after twenty days", verdict: "Fail", categories: "Policy Violation", calls: 10 },
] satisfies Array<{ id: string; label: string; verdict: Verdict; categories: string; calls: number }>;
