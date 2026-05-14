# SafePulse Compliance Readiness Checklist

## Scope
This project is a health risk screening application and is not a diagnostic medical device.

## Controls Implemented
- Session cookies configured with `HttpOnly`, `SameSite=Lax`, and optional `Secure`.
- Password hashing via Werkzeug hash functions for user credentials.
- Persistent request rate limiting (SQLite-backed) per route scope and client identity.
- Request observability with request IDs and latency logging.
- Input validation for authentication and prediction forms.
- Medical disclaimer present in user-facing prediction output.

## Remaining Gaps (Before Production/Enterprise Use)
- Add CSRF protection for all state-changing forms.
- Add centralized secrets management and key rotation policy.
- Move rate limiter and session management to Redis for multi-instance deployment.
- Add audit log retention policy and alerting (failed auth spikes, abuse events).
- Complete accessibility audit (keyboard focus order, color contrast, screen reader labels).
- Complete localization QA for all supported languages and encoding validation.
- Add documented data retention/deletion policy and consent flows for health data.

## Operational Checklist
1. Set `FLASK_SECRET_KEY` in environment.
2. Set `SESSION_COOKIE_SECURE=1` behind HTTPS.
3. Set `FLASK_DEBUG=0` in production.
4. If behind trusted proxy, set `TRUST_X_FORWARDED_FOR=1`; otherwise keep `0`.
5. Configure log aggregation and monitor `X-Request-ID` traces.

## Clinical Safety Note
Predictions are risk estimates and must not be used as a standalone diagnosis or treatment decision.
