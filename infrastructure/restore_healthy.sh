#!/usr/bin/env bash
# Manual fallback: restores SAFEFIX_EXPECTED directly, bypassing SafeFix.
# Use this if you need to reset state outside of a SafeFix demo run
# (e.g. between test takes), NOT as part of the demoed remediation itself.
#
# Usage:
#   FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 SAFEFIX_EXPECTED=healthy-value \
#     ./restore_healthy.sh

set -euo pipefail

FUNCTION_NAME="${FUNCTION_NAME:-safefix-demo}"
AWS_REGION="${AWS_REGION:-us-east-1}"
SAFEFIX_EXPECTED="${SAFEFIX_EXPECTED:-healthy-value}"

aws lambda update-function-configuration \
  --function-name "${FUNCTION_NAME}" \
  --environment "Variables={SAFEFIX_EXPECTED=${SAFEFIX_EXPECTED}}" \
  --region "${AWS_REGION}"

echo "Restored. Confirming healthy invoke:"
sleep 3
aws lambda invoke --function-name "${FUNCTION_NAME}" --region "${AWS_REGION}" /tmp/safefix-restore.json
cat /tmp/safefix-restore.json
echo
