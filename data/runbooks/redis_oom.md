# Redis Out of Memory (OOM)

## Symptoms
- `OOM command not allowed when used memory > 'maxmemory'` errors.
- Writes are rejected while reads still work.
- Background save fails with `Cannot allocate memory`.

## Likely Root Cause
Memory reached `maxmemory` while the policy is `noeviction`. The usual trigger is keys, often
sessions, written without a TTL so that they never expire.

## Diagnosis
1. Compare `used_memory` with `maxmemory`.
2. Check `maxmemory-policy` and the `evicted_keys` counter.
3. Compare total keys with keys that have an expiry to find a missing TTL.

## Remediation
1. Raise `maxmemory` temporarily if the host has headroom.
2. Add a TTL to the affected key prefix and backfill expiry on existing keys.
3. Use `volatile-lru` or `allkeys-lru` for pure cache data.
4. Avoid restarting first: a failed background save means recent data can be lost.

## Severity
CRITICAL when writes are rejected. MEDIUM when memory exceeds 85%.
