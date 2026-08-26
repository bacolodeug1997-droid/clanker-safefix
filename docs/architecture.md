# Architecture

## Diagram

```
                         ┌─────────────────────────┐
                         │        Human User        │
                         │      (CLI: cli.py)       │
                         └────────────┬─────────────┘
                                      │ trigger / approve / reject
                                      ▼
                         ┌─────────────────────────┐
                         │   ClankerAdapter          │
                         │  (LocalDeterministicAdapter│
                         │   is what's actually used) │
                         │  - investigate()           │
                         │  - diagnose()               │
                         │  - generate_plan()           │
                         │  NO AWS write credentials     │
                         └────────────┬─────────────┘
                     read-only calls  │  approved plan (only, via runner.py)
                                      ▼                     ▼
        ┌─────────────────────────┐        ┌─────────────────────────┐
        │     LambdaGateway          │        │        Runner              │
        │  (Boto3LambdaGateway)      │        │  - owns AWS write creds    │
        │  - get_function_config     │◄───────┤  - re-validates plan       │
        │  - invoke                  │  fresh  │  - re-checks approval      │
        │  - get_recent_log_events   │  lookup │  - replay protection       │
        │  - update_environment_var  │  before │  - whitelist enforcement   │
        │    (ONLY write method)     │  write  └────────────┬─────────────┘
        └────────────┬─────────────┘                       │
                      │                                      │
                      ▼                                      ▼
              ┌───────────────────────────────────────────────┐
              │                 AWS (sandbox account)            │
              │   Lambda function  +  CloudWatch Logs  +  IAM     │
              └───────────────────────────────────────────────┘
                                      │
                                      ▼
                         ┌─────────────────────────┐
                         │  verification.py + postmortem.py │
                         │  (read-only, no credentials)      │
                         └─────────────────────────┘
```

## Component table

| Component | Module | Holds AWS write creds? | Responsibility |
|---|---|---|---|
| CLI orchestrator | `cli.py` | No | Runs the staged flow, prints output |
| Reasoning layer | `clanker_adapter.py`, `evidence.py`, `diagnosis.py`, `plan.py` | No | Investigate, diagnose, propose a plan — never executes |
| Approval | `approval.py` | No | Human approve/reject gate |
| AWS gateway (read) | `aws_client.py` | Read-only in practice (used by reasoning layer + verification) | Structured AWS access, single interface |
| Runner | `runner.py` | **Yes — the only component that does** | Re-validates and executes the one whitelisted write action |
| Verification | `verification.py` | No (uses gateway's read/invoke methods) | Real-evidence proof of recovery |
| Postmortem | `postmortem.py` | No | Templates the incident record into a report |
| Event log | `event_log.py` | No | Persists incident records; enforces replay protection |

## Trust boundaries

1. **Human ↔ Agent** — the agent's plan is always advisory. `approval.py` is the
   only place a plan's `status` can move from `awaiting_approval` toward
   execution, and it requires the literal string `APPROVE`.
2. **Agent ↔ Runner** — `runner.py` never trusts that a plan was already
   validated upstream; it re-runs `validate_plan()` itself, and separately
   requires an `ApprovalDecision` whose `incident_id` matches the plan's.
3. **Runner ↔ AWS** — the runner performs a **fresh live lookup**
   (`get_function_configuration`) of the target immediately before writing,
   and aborts if the live `FunctionName` doesn't match the plan's claimed
   target. This is the concrete implementation of "resolve unknown values
   from real runtime outputs rather than hallucinated IDs."

## Credential boundaries

- The reasoning layer (`clanker_adapter.py` and everything it calls) is
  constructed with a `LambdaGateway` but never calls
  `update_environment_variable` — only `Runner` does.
- In a real deployment, this should be enforced at the IAM level too, not just
  in application code: see `infrastructure/runner-policy.json` for a
  least-privilege policy scoped to exactly the calls the runner needs, on
  exactly one function ARN.
- Nothing in this codebase logs or serializes AWS credentials; `RunResult`
  only stores `ResponseMetadata`, not raw credentials or secrets.
