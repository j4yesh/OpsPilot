"""PII redaction and role-based access control."""

from __future__ import annotations

import ipaddress
import re
from enum import StrEnum

# --- PII redaction -----------------------------------------------------------

# Order matters: credentials go first so that, for example, the password in
# "redis://user:pass@host.example" is not mistaken for part of an email address.
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Credentials embedded in a URL
    (re.compile(r"(://[^\s:/@]*:)[^\s/@]+(?=@)"), r"\1[REDACTED_SECRET]"),
    # JSON Web Tokens
    (
        re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*"),
        "[REDACTED_TOKEN]",
    ),
    # Authorization header values
    (
        re.compile(r"\b(Bearer|Basic)\s+(?!\[REDACTED)[\w.~+/=-]{6,}", re.IGNORECASE),
        r"\1 [REDACTED_TOKEN]",
    ),
    # key=value, key: value and "key":"value" secrets
    (
        re.compile(
            r"\b((?:access_|refresh_|auth_|id_)?token|api[_-]?key|client_secret"
            r"|secret|password|passwd|pwd)"
            r"(\"?\s*[=:]\s*[\"']?)(?!\[REDACTED)[^\s\"',;&}]{8,}",
            re.IGNORECASE,
        ),
        r"\1\2[REDACTED_SECRET]",
    ),
    (
        re.compile(r"\b[\w.%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
)

# Broad candidates, confirmed by `ipaddress` so timestamps such as 09:14:02 survive.
_IPV6_CANDIDATE = re.compile(r"(?<![\w:.])[0-9A-Fa-f]*:[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*(?![\w:])")
_IPV4_CANDIDATE = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w]|\.\d)")


def _redact_ip(match: re.Match[str]) -> str:
    candidate = match.group()
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return candidate
    return "[REDACTED_IP]"


def redact_pii(text: str) -> str:
    """Replace emails, tokens, secrets and IP addresses with placeholders."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    text = _IPV6_CANDIDATE.sub(_redact_ip, text)
    return _IPV4_CANDIDATE.sub(_redact_ip, text)


# --- RBAC --------------------------------------------------------------------


class Role(StrEnum):
    VIEWER = "VIEWER"
    ONCALL_ADMIN = "ONCALL_ADMIN"


_READ_TOOLS = frozenset({"search_logs", "query_runbooks"})
_WRITE_TOOLS = frozenset({"draft_incident_report", "restart_service"})

TOOL_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.VIEWER: _READ_TOOLS,
    Role.ONCALL_ADMIN: _READ_TOOLS | _WRITE_TOOLS,
}


class AccessDeniedError(PermissionError):
    """Raised when a role may not call a tool."""


def is_allowed(role: str, tool: str) -> bool:
    """Return whether `role` may call `tool`. Unknown roles and tools are denied."""
    try:
        return tool in TOOL_PERMISSIONS[Role(role)]
    except ValueError:
        return False


def require_permission(role: str, tool: str) -> None:
    """Raise AccessDeniedError unless `role` may call `tool`."""
    if not is_allowed(role, tool):
        raise AccessDeniedError(f"RBAC_DENIED: role '{role}' may not call '{tool}'")
