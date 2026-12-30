# Auth JWT Expiry and Signing Key Rotation

## Symptoms
- `JWT validation failed: token expired` errors and a spike in 401 responses.
- Token refresh fails with `unknown signing key id`.
- Users are logged out and cannot sign back in.

## Likely Root Cause
Tokens expire normally, but refresh fails because the JWKS cache is stale after a signing key
rotation. Validators do not recognise the new `kid`. Clock skew is a less common cause.

## Diagnosis
1. Compare the `kid` on rejected tokens with the cached key set.
2. Check the JWKS cache age and the last refresh result.
3. Check the NTP offset to rule out clock skew.

## Remediation
1. Force a JWKS cache refresh, or restart the auth service to clear the cache.
2. Keep the old and new keys published together during rotation.
3. Refresh the JWKS automatically when an unknown `kid` is seen.

## Severity
CRITICAL when most logins fail. HIGH when the 401 rate exceeds 5%.
