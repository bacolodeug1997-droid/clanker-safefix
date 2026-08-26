\# SafeFix Demo



\## Purpose



This document describes the verified SafeFix demonstration against a real AWS

Lambda function.



The demo intentionally creates a controlled incident, allows SafeFix to

investigate and diagnose the failure, generates a constrained remediation plan,

waits for human approval, applies the approved change, verifies recovery with a

real Lambda invocation, and generates a postmortem.



\## Demo Environment



\- AWS service: Lambda

\- Region: `us-east-1`

\- Lambda function: `safefix-demo`

\- Runtime: Python 3.12

\- Expected environment variable: `SAFEFIX\_EXPECTED`

\- Known-correct value: `healthy-value`

\- AWS CLI profile: `safefix`



\## Expected Workflow



```text

HEALTHY

&#x20; ↓

CONTROLLED INCIDENT

&#x20; ↓

INVESTIGATE

&#x20; ↓

DIAGNOSE

&#x20; ↓

PLAN

&#x20; ↓

HUMAN APPROVAL

&#x20; ↓

APPLY

&#x20; ↓

VERIFY

&#x20; ↓

POSTMORTEM

&#x20; ↓

RESOLVED

