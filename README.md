# OpsPilot

An incident triage agent. It diagnoses simulated outages by searching service logs, retrieving
runbooks and producing a validated incident report. LangGraph runs the workflow, and every tool
sits behind a Model Context Protocol (MCP) server that enforces role-based access control.

## Architecture

```
incident + role
      |
 triage_node   LLM chooses the tools to call
      |
  tool_node    runs them through MCP under the user's role
      |                 |
      |                 +--> MCP server (stdio): RBAC -> logs (redacted) / runbooks / restart
      |
 report_node   LLM writes the report; the MCP server authorizes and validates it
      |
 IncidentReport
```

| Tool | VIEWER | ONCALL_ADMIN |
|---|:---:|:---:|
| `search_logs` | yes | yes |
| `query_runbooks` | yes | yes |
| `draft_incident_report` | no | yes |
| `restart_service` (simulated) | no | yes |

### Guardrails

- **Redaction:** emails, IP addresses, tokens and secrets are removed on the server before logs
  reach the LLM. It is regex based, so it covers known formats only.
- **RBAC:** checked on the server for every call. Unknown roles are denied. The `role` parameter
  is hidden from the LLM and set by the agent.
- **Grounding:** a report is rejected unless each evidence line appears verbatim in the logs.
- **Restarts:** tools are chosen before any log is read, so log content cannot trigger one.

The server trusts the role its client sends. That is fine for a local stdio demo, but a networked
deployment must derive the role from an authenticated identity.

## Quickstart

Requires Python 3.11+ on Linux, macOS or WSL2, and an API key for Anthropic, OpenAI or Gemini.
On Windows, Smart App Control may block some native dependencies; use WSL2 in that case.

```bash
python3 -m venv ~/.venvs/opspilot
source ~/.venvs/opspilot/bin/activate
pip install -r requirements.txt
cp .env.example .env    # set the provider, model and key
```

Run these from the project root:

```bash
# Diagnose an incident
python -m src.agent "Redis is rejecting all writes" --role ONCALL_ADMIN

# The same request as a VIEWER is denied a report
python -m src.agent "Redis is rejecting all writes" --role VIEWER

# Search the runbooks only; no API key needed
python -m src.rag "users cannot sign in"
```

The first run downloads the embedding model (about 80 MB).

### Docker

```bash
docker build -t opspilot .
docker run --rm --env-file .env opspilot src.agent "Redis is rejecting all writes" --role ONCALL_ADMIN
docker run --rm --env-file .env opspilot eval.run_eval
```

## Evaluation

```bash
python -m eval.run_eval
```

This runs 10 scenarios (8 `ONCALL_ADMIN`, 2 `VIEWER`) and makes at least 20 LLM calls, which your
provider will bill. The scoring rules are documented at the top of `eval/run_eval.py`.

### Results

_Not run yet. Paste the output of `python -m eval.run_eval` here._

| Metric | Result |
|---|---|
| Tool-Call Accuracy | TBD |
| Root-Cause Accuracy | TBD |
| RBAC Enforcement | TBD |
| Avg Latency | TBD |
| Token Usage | TBD |
