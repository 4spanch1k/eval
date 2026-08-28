export type ApiVerdict = "pass" | "fail";
export type ApiRunStatus = "completed" | "incomplete";
export type ApiIssueCategory =
  | "hallucination"
  | "language_mismatch"
  | "policy_violation"
  | "missing_escalation"
  | "privacy_violation"
  | "other";
export type ApiSeverity = "low" | "medium" | "high" | "critical";
export type ApiSpeaker = "user" | "agent" | "system";
export type EvidenceKind = "trigger" | "violation";

export type EvidenceResponse = {
  turn_index: number;
  speaker: ApiSpeaker;
  text: string;
  kind: EvidenceKind;
};

export type IssueResponse = {
  id: string;
  category: ApiIssueCategory;
  severity: ApiSeverity;
  message: string;
  explanation: string;
  evidence: EvidenceResponse[];
  criterion_id: string | null;
  criterion_text: string | null;
  severity_reason: string | null;
};

export type ConversationResultResponse = {
  id: string;
  name: string;
  verdict: ApiVerdict;
  complete: boolean;
  issues: IssueResponse[];
  provider_calls: number | null;
};

export type RunDetailResponse = {
  id: string;
  status: ApiRunStatus;
  started_at: string | null;
  completed_at: string | null;
  summary: {
    total: number;
    passed: number;
    failed: number;
  };
  conversations: ConversationResultResponse[];
};

export type EvaluationContextSummary = {
  id: string;
  title: string;
  description: string;
};

export type DemoRunFetchResult =
  | { ok: true; data: RunDetailResponse }
  | { ok: false };

export type EvaluateVapiCallError =
  | "invalid_call"
  | "not_found"
  | "upstream_unavailable"
  | "integration_not_configured"
  | "evaluation_failed"
  | "api_unavailable";

export type EvaluateVapiCallResult =
  | { ok: true; data: RunDetailResponse }
  | { ok: false; error: EvaluateVapiCallError };

export type EvaluationContextsFetchResult =
  | { ok: true; data: EvaluationContextSummary[] }
  | { ok: false };

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export async function fetchDemoRun(): Promise<DemoRunFetchResult> {
  const baseUrl = evalApiBaseUrl();

  try {
    const response = await fetch(`${baseUrl}/api/runs/demo`, {
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    if (!response.ok) {
      return { ok: false };
    }
    return { ok: true, data: parseRunDetailResponse(await response.json()) };
  } catch {
    return { ok: false };
  }
}

export async function fetchEvaluationContexts(): Promise<EvaluationContextsFetchResult> {
  try {
    const response = await fetch(`${evalApiBaseUrl()}/api/evaluation-contexts`, {
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    if (!response.ok) return { ok: false };
    const values = array(await response.json(), "evaluation contexts");
    return {
      ok: true,
      data: values.map((value) => {
        const context = record(value, "evaluation context");
        return {
          id: text(context.id, "evaluation context id"),
          title: text(context.title, "evaluation context title"),
          description: text(context.description, "evaluation context description"),
        };
      }),
    };
  } catch {
    return { ok: false };
  }
}

export async function evaluateVapiCall(
  callId: string,
  evaluationContextId: string,
): Promise<EvaluateVapiCallResult> {
  const normalizedCallId = callId.trim();
  const normalizedContextId = evaluationContextId.trim();
  if (!normalizedCallId || !normalizedContextId) {
    return { ok: false, error: "invalid_call" };
  }

  const search = new URLSearchParams({
    evaluation_context_id: normalizedContextId,
  });

  try {
    const response = await fetch(
      `${evalApiBaseUrl()}/api/runs/vapi/${encodeURIComponent(normalizedCallId)}/demo?${search.toString()}`,
      {
        method: "POST",
        cache: "no-store",
        headers: { Accept: "application/json" },
      },
    );
    if (!response.ok) {
      return { ok: false, error: errorForStatus(response.status) };
    }
    return { ok: true, data: parseRunDetailResponse(await response.json()) };
  } catch {
    return { ok: false, error: "api_unavailable" };
  }
}

function evalApiBaseUrl(): string {
  const configuredBaseUrl = process.env.EVAL_API_BASE_URL?.trim();
  return (configuredBaseUrl || DEFAULT_API_BASE_URL).replace(/\/$/, "");
}

function errorForStatus(status: number): EvaluateVapiCallError {
  if (status === 400) return "invalid_call";
  if (status === 404) return "not_found";
  if (status === 502) return "upstream_unavailable";
  if (status === 503) return "integration_not_configured";
  if (status === 500) return "evaluation_failed";
  return "api_unavailable";
}

export function parseRunDetailResponse(value: unknown): RunDetailResponse {
  const run = record(value, "run detail");
  const summary = record(run.summary, "run summary");
  const conversations = array(run.conversations, "conversations").map(parseConversation);

  return {
    id: text(run.id, "run id"),
    status: oneOf(run.status, ["completed", "incomplete"] as const, "run status"),
    started_at: nullableText(run.started_at, "started_at"),
    completed_at: nullableText(run.completed_at, "completed_at"),
    summary: {
      total: nonNegativeInteger(summary.total, "summary.total"),
      passed: nonNegativeInteger(summary.passed, "summary.passed"),
      failed: nonNegativeInteger(summary.failed, "summary.failed"),
    },
    conversations,
  };
}

function parseConversation(value: unknown): ConversationResultResponse {
  const conversation = record(value, "conversation");
  return {
    id: text(conversation.id, "conversation id"),
    name: text(conversation.name, "conversation name"),
    verdict: oneOf(conversation.verdict, ["pass", "fail"] as const, "conversation verdict"),
    complete: boolean(conversation.complete, "conversation complete"),
    issues: array(conversation.issues, "conversation issues").map(parseIssue),
    provider_calls: nullableNonNegativeInteger(conversation.provider_calls, "provider_calls"),
  };
}

function parseIssue(value: unknown): IssueResponse {
  const issue = record(value, "issue");
  return {
    id: text(issue.id, "issue id"),
    category: oneOf(
      issue.category,
      ["hallucination", "language_mismatch", "policy_violation", "missing_escalation", "privacy_violation", "other"] as const,
      "issue category",
    ),
    severity: oneOf(issue.severity, ["low", "medium", "high", "critical"] as const, "issue severity"),
    message: text(issue.message, "issue message"),
    explanation: text(issue.explanation, "issue explanation"),
    evidence: array(issue.evidence, "issue evidence").map(parseEvidence),
    criterion_id: nullableText(issue.criterion_id, "criterion_id"),
    criterion_text: nullableText(issue.criterion_text, "criterion_text"),
    severity_reason:
      issue.severity_reason === undefined || issue.severity_reason === null
        ? null
        : text(issue.severity_reason, "severity_reason"),
  };
}

function parseEvidence(value: unknown): EvidenceResponse {
  const evidence = record(value, "evidence");
  return {
    turn_index: nonNegativeInteger(evidence.turn_index, "evidence turn_index"),
    speaker: oneOf(evidence.speaker, ["user", "agent", "system"] as const, "evidence speaker"),
    text: text(evidence.text, "evidence text"),
    kind:
      evidence.kind === undefined || evidence.kind === null
        ? "violation"
        : oneOf(evidence.kind, ["trigger", "violation"] as const, "evidence kind"),
  };
}

function record(value: unknown, field: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`${field} must be an object`);
  }
  return value as Record<string, unknown>;
}

function array(value: unknown, field: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new Error(`${field} must be an array`);
  }
  return value;
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new Error(`${field} must be a non-empty string`);
  }
  return value;
}

function nullableText(value: unknown, field: string): string | null {
  return value === null ? null : text(value, field);
}

function boolean(value: unknown, field: string): boolean {
  if (typeof value !== "boolean") {
    throw new Error(`${field} must be a boolean`);
  }
  return value;
}

function nonNegativeInteger(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new Error(`${field} must be a non-negative integer`);
  }
  return value;
}

function nullableNonNegativeInteger(value: unknown, field: string): number | null {
  return value === null ? null : nonNegativeInteger(value, field);
}

function oneOf<const Values extends readonly string[]>(
  value: unknown,
  values: Values,
  field: string,
): Values[number] {
  if (typeof value !== "string" || !values.includes(value)) {
    throw new Error(`${field} has an unsupported value`);
  }
  return value as Values[number];
}
