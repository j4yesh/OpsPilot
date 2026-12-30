"""FastMCP server exposing the OpsPilot tools over stdio.

Every tool checks the caller's role before doing any work. The role is supplied by the MCP
client, so this models authorization only: a networked deployment must derive the role from an
authenticated identity instead of trusting an argument.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from src import rag
from src.guardrails import AccessDeniedError, redact_pii, require_permission
from src.schemas import IncidentReport, Service

LOG_DIR = Path(__file__).resolve().parent.parent / "data" / "logs"

# Logs go to stderr; stdout carries the MCP protocol.
logger = logging.getLogger("opspilot.audit")
mcp = FastMCP("opspilot")


def _authorize(role: str, tool: str) -> None:
    try:
        require_permission(role, tool)
    except AccessDeniedError as exc:
        logger.warning("denied tool=%s role=%r", tool, role)
        raise ToolError(str(exc)) from exc


def _read_log(service: Service) -> str:
    return redact_pii((LOG_DIR / f"{service.value}.log").read_text(encoding="utf-8"))


@mcp.tool
def search_logs(service: Service, role: str) -> str:
    """Return the recent log lines of one service, with PII and secrets redacted."""
    _authorize(role, "search_logs")
    return _read_log(service)


@mcp.tool
def query_runbooks(query: str, role: str) -> list[rag.RunbookMatch]:
    """Find the runbooks that best match a description of the symptoms."""
    _authorize(role, "query_runbooks")
    return rag.query_runbooks(query, top_k=2)


@mcp.tool
def draft_incident_report(report_json: str, role: str) -> str:
    """Validate an incident report and return it as normalised JSON.

    Every evidence line must appear verbatim in the redacted logs.
    """
    _authorize(role, "draft_incident_report")
    try:
        report = IncidentReport.model_validate_json(report_json)
    except ValidationError as exc:
        raise ToolError(f"INVALID_REPORT: {exc}") from exc

    known = {line.strip() for service in Service for line in _read_log(service).splitlines()}
    unknown = [line for line in report.evidence_log_lines if line not in known]
    if unknown:
        raise ToolError(f"INVALID_REPORT: evidence lines not found in the logs: {unknown}")
    return report.model_dump_json()


@mcp.tool
def restart_service(service: Service, role: str) -> str:
    """Restart a service (simulated). Use only when the user explicitly asks for a restart."""
    _authorize(role, "restart_service")
    logger.warning("simulated restart service=%s role=%s", service.value, role)
    return f"SIMULATED: {service.value} restarted. No real system was changed."


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    mcp.run(transport="stdio", show_banner=False)
