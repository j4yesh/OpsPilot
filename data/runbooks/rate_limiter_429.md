# Rate Limiter 429 Too Many Requests

## Symptoms
- `429 Too Many Requests` responses from a provider or gateway.
- Remaining quota drops to zero within the rate limit window.
- Failures continue because clients retry straight away.

## Likely Root Cause
Request volume exceeds the rate limit quota. A batch job sharing the quota with customer
traffic is a common trigger, and retries that ignore `Retry-After` make it worse.

## Diagnosis
1. Check the remaining quota, the limit and the window.
2. Break requests down by caller to find the dominant source.
3. Confirm whether retries honour `Retry-After`.

## Remediation
1. Pause or throttle the batch job that is consuming the quota.
2. Honour `Retry-After` and use exponential backoff with jitter.
3. Give batch and customer traffic separate quotas.
4. Request a higher limit only if normal traffic needs it.

## Severity
HIGH when customer requests fail. LOW when only batch work is delayed.
