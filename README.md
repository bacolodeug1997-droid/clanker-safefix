# Clanker SafeFix — AI-Powered Lambda Incident Response Agent

**Status: Implementation v0.1 — for independent architectural review, not final.**

SafeFix investigates a broken AWS Lambda function, diagnoses the root cause from
real evidence, proposes a single structured remediation action, and refuses to
touch AWS until a human explicitly approves it. On approval, a separate
credential-owning runner executes only that one whitelisted action, verifies
the fix with a real invocation, and generates a short postmortem.

```
INCIDENT → INVESTIGATE → DIAGNOSE → PLAN → HUMAN REVIEW → APPROVE/REJECT → APPLY → VERIFY → POSTMORTEM
```

Built for the DevKada + Clanker Cloud Build Challenge 2026, Marketplace Agent
Track. See `docs/clanker-integration.md` for exactly which parts of this are
Clanker-specific vs. independent, and which Clanker capabilities are still
`[VERIFY]`.

## What this MVP does (and only this)

- Handles **one** incident type: a required Lambda environment variable
  (`SAFEFIX_EXPECTED`) being missing or wrong.
- Never gives the AI reasoning layer AWS write credentials or shell access.
- Never executes anything without an explicit human "APPROVE".
- Never accepts "the AWS API call succeeded" as proof of a fix — verification
  is a real invocation.

See `docs/known-limitations.md` for everything explicitly out of scope.

## Quickstart

```bash
# 1. Install dependencies (only needed for the real AWS-backed CLI; unit tests don't need this)
pip install -r requirements.txt --break-system-packages

# 2. Deploy the demo Lambda + execution role
cd infrastructure
FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 SAFEFIX_EXPECTED=healthy-value ./deploy.sh

# 3. Configure SafeFix
cd ..
cp .env.example .env
# edit .env if you used different values above

# 4. Break it on purpose
cd infrastructure
FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 ./trigger_incident.sh

# 5. Run SafeFix
cd ..
set -a; source .env; set +a
python -m safefix.cli
```

At the approval prompt, try typing something other than `APPROVE` first to see
the reject path (nothing changes), then re-run and type `APPROVE` to see the
full apply → verify → postmortem flow.

### Quickstart (Windows CMD)

The commands below mirror the Bash Quickstart exactly (same AWS API calls, same
logic) using native `cmd.exe` syntax — no WSL or Bash required.

```cmd
:: 1. Install dependencies (only needed for the real AWS-backed CLI; unit tests don't need this)
.venv\Scripts\pip.exe install -r requirements.txt

:: 2. Deploy the demo Lambda + execution role
cd infrastructure
set "FUNCTION_NAME=safefix-demo"
set "AWS_REGION=us-east-1"
set "SAFEFIX_EXPECTED=healthy-value"
set "ROLE_NAME=safefix-demo-exec-role"

aws iam get-role --role-name %ROLE_NAME% >nul 2>&1
if errorlevel 1 (
  aws iam create-role --role-name %ROLE_NAME% --assume-role-policy-document file://trust-policy.json --description "Least-privilege execution role for the SafeFix demo Lambda"
  aws iam attach-role-policy --role-name %ROLE_NAME% --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  echo Waiting for IAM role propagation...
  timeout /t 10 /nobreak >nul
) else (
  echo Role %ROLE_NAME% already exists, reusing it.
)

for /f "delims=" %i in ('aws iam get-role --role-name %ROLE_NAME% --query "Role.Arn" --output text') do set ROLE_ARN=%i

set "WORKDIR=%TEMP%\safefix-build"
rmdir /s /q "%WORKDIR%" 2>nul
mkdir "%WORKDIR%"
copy lambda_function.py "%WORKDIR%\" >nul
powershell -NoProfile -Command "Compress-Archive -Path '%WORKDIR%\lambda_function.py' -DestinationPath '%WORKDIR%\function.zip' -Force"

aws lambda get-function --function-name %FUNCTION_NAME% --region %AWS_REGION% >nul 2>&1
if errorlevel 1 (
  aws lambda create-function --function-name %FUNCTION_NAME% --runtime python3.12 --role %ROLE_ARN% --handler lambda_function.handler --zip-file fileb://%WORKDIR%\function.zip --environment "Variables={SAFEFIX_EXPECTED=%SAFEFIX_EXPECTED%}" --timeout 10 --memory-size 128 --region %AWS_REGION%
) else (
  aws lambda update-function-code --function-name %FUNCTION_NAME% --zip-file fileb://%WORKDIR%\function.zip --region %AWS_REGION%
)

rmdir /s /q "%WORKDIR%"

aws lambda invoke --function-name %FUNCTION_NAME% --region %AWS_REGION% "%TEMP%\safefix-invoke.json" >nul
type "%TEMP%\safefix-invoke.json"

:: 3. Configure SafeFix
cd ..
copy .env.example .env
:: edit .env if you used different values above
set SAFEFIX_FUNCTION_NAME=safefix-demo
set SAFEFIX_AWS_REGION=us-east-1
set SAFEFIX_REQUIRED_ENV_KEY=SAFEFIX_EXPECTED
set SAFEFIX_KNOWN_CORRECT_VALUE=healthy-value
set SAFEFIX_LOG_LOOKBACK_SECONDS=300
set SAFEFIX_STATE_DIR=.safefix_state

:: 4. Break it on purpose
cd infrastructure
aws lambda update-function-configuration --function-name %FUNCTION_NAME% --environment "Variables={}" --region %AWS_REGION%
timeout /t 3 /nobreak >nul
aws lambda invoke --function-name %FUNCTION_NAME% --region %AWS_REGION% "%TEMP%\safefix-incident.json"
type "%TEMP%\safefix-incident.json"

:: 5. Run SafeFix
cd ..
.venv\Scripts\python.exe -m safefix.cli
```

> **Note:** the `for /f %i in (...)` line above uses single `%i` because it's meant
> to be run interactively in a `cmd.exe` window (pasted or typed line by line).
> If you ever save this as a standalone `.bat` file instead, change `%i` to `%%i`.

### Cleanup

```bash
cd infrastructure
FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 ./cleanup.sh
cd ..
rm -rf .safefix_state
```

### Cleanup (Windows CMD)

```cmd
cd infrastructure
set "FUNCTION_NAME=safefix-demo"
set "AWS_REGION=us-east-1"
set "ROLE_NAME=safefix-demo-exec-role"

echo == Deleting Lambda function %FUNCTION_NAME% ==
aws lambda delete-function --function-name %FUNCTION_NAME% --region %AWS_REGION%

echo == Deleting CloudWatch log group ==
aws logs delete-log-group --log-group-name "/aws/lambda/%FUNCTION_NAME%" --region %AWS_REGION%

echo == Detaching and deleting IAM role %ROLE_NAME% ==
aws iam detach-role-policy --role-name %ROLE_NAME% --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam delete-role --role-name %ROLE_NAME%

cd ..
rmdir /s /q .safefix_state
echo Cleanup complete.
```

> Note: CMD continues past failed commands by default (unlike the `.sh` script's
> explicit `|| true` under `set -e`), so no special error-suppression syntax is
> needed here to match that behavior.

## Repository structure

```
safefix/
├── README.md
├── requirements.txt
├── .env.example
├── src/safefix/          # the agent — see module docstrings for what each piece does
├── infrastructure/       # demo Lambda source + deploy/trigger/restore/cleanup scripts
├── tests/unit/           # 25 unit tests, no AWS/boto3/network dependency (fakes.py)
├── tests/integration/    # instructions for testing against real AWS (not automated)
├── examples/sample_plan.json   # a real plan JSON, generated by the actual code
└── docs/
    ├── architecture.md
    ├── security.md
    ├── clanker-integration.md
    ├── demo.md
    ├── cleanup.md
    └── known-limitations.md
```

## Running tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -t . -v
```

25 tests, all passing at time of writing, covering: healthy/broken evidence
interpretation, diagnosis refusing to guess, plan schema + action whitelist,
reject path, approve path, unauthorized-action refusal, nonexistent-resource
refusal, hallucinated-resource-ID protection (live lookup mismatch), replay
protection, and verification correctly distinguishing "API call succeeded"
from "function actually works." See `tests/unit/` for the full list and
`docs/security.md` for how each maps to a specific risk.

## Documentation

- **`docs/architecture.md`** — components, trust boundaries, credential boundaries, data flow.
- **`docs/security.md`** — threat-model-style review (risk → mitigation).
- **`docs/clanker-integration.md`** — what's CONFIRMED vs. `[VERIFY CLANKER CAPABILITY]`, and how the Clanker boundary is isolated.
- **`docs/demo.md`** — step-by-step demo script.
- **`docs/cleanup.md`** — full teardown instructions.
- **`docs/known-limitations.md`** — explicit out-of-scope list; read this before assuming a capability exists.