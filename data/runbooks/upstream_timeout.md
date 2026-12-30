# Upstream Timeout

## Symptoms
- `upstream request timed out` errors and `504 Gateway Timeout` responses.
- Latency sits exactly at the configured timeout.
- Worker threads are saturated waiting on a dependency.

## Likely Root Cause
A downstream dependency is slow or unavailable. Retries without backoff and a disabled circuit
breaker spread the failure to the calling service.

## Diagnosis
1. Identify which upstream appears in the timeout errors.
2. Check the health of the other dependencies to isolate the fault.
3. Review retry count, backoff and circuit breaker state.

## Remediation
1. Enable the circuit breaker for the failing upstream and serve a fallback.
2. Reduce retries and add exponential backoff with jitter.
3. Escalate to the team that owns the upstream.
4. Restarting the caller only frees threads briefly and does not fix the upstream.

## Severity
CRITICAL when a customer purchase path is blocked. HIGH when requests are degraded.
