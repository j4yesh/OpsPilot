# Database Connection Pool Exhaustion

## Symptoms
- `connection pool exhausted` or `timeout acquiring connection` errors.
- `remaining connection slots are reserved` errors from the server.
- Active connections at `max_size` while database CPU stays low.

## Likely Root Cause
Clients hold connections without returning them, usually because of a connection leak or
long `idle in transaction` sessions after a deploy. Low CPU points to a leak, not real load.

## Diagnosis
1. Compare active, idle and waiting counts with the pool maximum.
2. List sessions that are idle in transaction, grouped by application.
3. Check whether the start time matches a recent client deploy.

## Remediation
1. Roll back the client release that introduced the leak.
2. Terminate idle-in-transaction sessions from that client.
3. Set `idle_in_transaction_session_timeout` and enable pool leak detection.
4. Do not raise the pool size before the leak is fixed.

## Severity
CRITICAL when requests are queueing for connections. HIGH when utilisation exceeds 90%.
