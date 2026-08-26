\# Security Model



SafeFix is designed around a simple safety boundary: the reasoning and planning

layers can investigate AWS and propose a remediation, but they do not directly

execute the AWS write.



\## Core Safety Controls



\### 1. Human approval is required



SafeFix does not modify AWS immediately after generating a remediation plan.



The workflow pauses for explicit human approval. The expected approval input is:



`APPROVE`



Any other decision follows the rejection path and must not perform an AWS write.



\### 2. The runner is the only write path



The reasoning layer can investigate, diagnose, and generate a structured plan.

The `Runner` is the component responsible for executing the approved action.



The current MVP exposes only one remediation write operation:



`update\_environment\_variable()`



This limits the blast radius of the demonstration workflow.



\### 3. Plans are validated again before execution



The runner does not blindly trust a plan that was validated earlier.



Before execution, it re-validates the plan and checks that:



\- the action is allowed;

\- the required parameters are present;

\- the target is valid;

\- the approval decision matches the incident ID;

\- the incident has not already been applied.



This provides a second validation boundary between planning and execution.



\### 4. Live target verification



Immediately before the write operation, SafeFix performs a fresh lookup of the

target Lambda configuration.



The runner verifies that the live function identity matches the function

claimed by the approved plan.



This prevents a stale or incorrect target identifier from being blindly used for

the remediation.



\### 5. Least-privilege AWS permissions



The repository includes `infrastructure/runner-policy.json` as the intended

IAM policy for the runner.



The policy permits only the AWS operations required by the MVP:



\- `lambda:GetFunctionConfiguration`

\- `lambda:InvokeFunction`

\- `lambda:UpdateFunctionConfiguration`

\- CloudWatch Logs read operations



The Lambda and CloudWatch Logs resources are represented using scoped ARN

placeholders for the target deployment.



The committed policy is therefore a deployment template rather than a claim

that the placeholder ARN values are production configuration.



\### 6. Verification is based on real behavior



SafeFix does not consider a successful AWS API call sufficient proof of recovery.



After remediation, it invokes the Lambda again and checks the expected healthy

response.



The incident is considered recovered only when the verification result matches

the expected healthy behavior.



\### 7. Evidence-based diagnosis



SafeFix is designed to avoid guessing the root cause.



For the current MVP incident, the diagnosis becomes conclusive only when the

required environment variable is missing or incorrect and the invocation/log

evidence explicitly references the same variable.



Otherwise, the diagnosis remains inconclusive and the remediation plan is not

generated.



\### 8. Replay protection



The event log records incident execution state.



The runner refuses replay of an incident that has already been applied. This

helps prevent accidental repeated execution of the same approved remediation.



\## Security Test Coverage



The unit test suite includes safety-focused cases covering:



\- rejected approvals producing zero write calls;

\- approved decisions executing exactly one write;

\- disallowed actions being rejected;

\- missing parameters being rejected;

\- shell-style actions being rejected;

\- approval/incident ID mismatches;

\- nonexistent targets being refused;

\- live target mismatches being refused;

\- replay of already-applied incidents being refused;

\- failed verification being reported as not recovered.



The test suite currently contains 25 tests, all passing.



\## Current MVP Security Boundary



SafeFix is a demonstration/MVP system and should not be interpreted as a

complete production incident-response platform.



The current implementation focuses on one controlled Lambda incident and one

whitelisted remediation action.



Production deployment would require additional operational controls such as

proper IAM role separation, secret management, monitoring, audit retention,

deployment isolation, and broader threat-model review.



\## Security Principle



The central design principle is:



\*\*Investigate first, require human approval, execute one constrained action,

then verify the actual system state.\*\*

