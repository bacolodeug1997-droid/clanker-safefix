#!/usr/bin/env bash
# Intentionally breaks the demo Lambda by removing SAFEFIX_EXPECTED.
# Fully reversible via restore_healthy.sh.
#
# Usage:
#   FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 ./trigger_incident.sh

set -euo pipefail

FUNCTION_NAME="${FUNCTION_NAME:-safefix-demo}"
AWS_REGION="${AWS_REGION:-us-east-1}"

echo "== Breaking ${FUNCTION_NAME}: removing SAFEFIX_EXPECTED =="
aws lambda update-function-configuration \
  --function-name "${FUNCTION_NAME}" \
  --environment "Variables={}" \
  --region "${AWS_REGION}"

echo "== Confirming it's actually broken =="
sleep 3
set +e
aws lambda invoke --function-name "${FUNCTION_NAME}" --region "${AWS_REGION}" /tmp/safefix-incident.json
set -e
cat /tmp/safefix-incident.json
echo
echo "Incident triggered. Run 'python -m safefix.cli' next."
