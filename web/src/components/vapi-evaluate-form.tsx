"use client";

import Link from "next/link";
import { FormEvent, useRef, useState } from "react";
import { ApiRunDetail } from "@/components/api-run-detail";
import {
  evaluateVapiCall,
  type EvaluateVapiCallError,
  type RunDetailResponse,
} from "@/lib/eval-api";

const ERROR_MESSAGES: Record<EvaluateVapiCallError, string> = {
  invalid_call: "Invalid or unsupported Vapi call",
  not_found: "Vapi call not found",
  upstream_unavailable: "Vapi is temporarily unavailable",
  integration_not_configured: "Vapi integration is not configured on the eval server",
  evaluation_failed: "The call could not be evaluated",
  api_unavailable: "Run API unavailable",
};

export function VapiEvaluateForm() {
  const [callId, setCallId] = useState("");
  const [run, setRun] = useState<RunDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const requestInFlight = useRef(false);
  const normalizedCallId = callId.trim();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (requestInFlight.current) return;
    if (!normalizedCallId) {
      setError("Enter a Vapi Call ID");
      setRun(null);
      return;
    }

    requestInFlight.current = true;
    setEvaluating(true);
    setError(null);
    setRun(null);
    try {
      const result = await evaluateVapiCall(normalizedCallId);
      if (result.ok) {
        setRun(result.data);
      } else {
        setError(ERROR_MESSAGES[result.error]);
      }
    } finally {
      requestInFlight.current = false;
      setEvaluating(false);
    }
  }

  return (
    <div className="vapi-evaluate-flow">
      <section className="panel vapi-evaluate-panel" aria-labelledby="vapi-evaluate-title">
        <div className="section-heading">
          <div>
            <span className="integration-label">Provider · Vapi</span>
            <h2 id="vapi-evaluate-title">Evaluate a completed call</h2>
            <p>Eval fetches the existing call from Vapi and evaluates its normalized transcript.</p>
          </div>
          <span className="demo-state">Development integration</span>
        </div>

        <form className="vapi-evaluate-form" onSubmit={handleSubmit}>
          <label htmlFor="vapi-call-id">Vapi Call ID</label>
          <div className="vapi-call-control">
            <input
              aria-describedby="vapi-call-guidance vapi-call-error"
              aria-invalid={error ? true : undefined}
              autoComplete="off"
              disabled={evaluating}
              id="vapi-call-id"
              name="callId"
              onChange={(event) => {
                setCallId(event.target.value);
                if (error) setError(null);
              }}
              placeholder="Enter an existing completed call ID"
              required
              type="text"
              value={callId}
            />
            <button
              className="button button-primary"
              disabled={evaluating || !normalizedCallId}
              type="submit"
            >
              {evaluating ? "Evaluating…" : "Evaluate call"}
            </button>
          </div>
          <p id="vapi-call-guidance">
            The call must already exist and be completed in Vapi. Credentials remain on the eval server.
          </p>
          <div aria-live="polite" id="vapi-call-error">
            {error ? <p className="vapi-form-error" role="alert">{error}</p> : null}
            {evaluating ? <p className="vapi-form-progress">Fetching and evaluating the call…</p> : null}
          </div>
          <footer>
            <span>One submission sends one evaluation request. Results are not persisted.</span>
            <Link className="quiet-link" href="/app/runs">Back to Test Runs</Link>
          </footer>
        </form>
      </section>

      {run ? (
        <div className="transient-run-result" aria-live="polite">
          <ApiRunDetail presentation="transient" run={run} />
        </div>
      ) : null}
    </div>
  );
}
