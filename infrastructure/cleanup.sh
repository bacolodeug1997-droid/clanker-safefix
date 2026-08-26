#!/usr/bin/env bash
# Deletes every AWS resource this demo created. Run after you're done
# demoing/testing to avoid leaving disposable resources around.
#
# Usage:
#   FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 ./cleanup.sh

set -euo pipefail

FUNCTION_NAME="${FUNCTION_NAME:-safefix-demo}"
AWS_REGION="${AWS_REGION:-us-east-1}"
ROLE_NAME="${ROLE_NAME:-safefix-demo-exec-role}"

echo "== Deleting Lambda function ${FUNCTION_NAME} =="
aws lambda delete-function --function-name "${FUNCTION_NAME}" --region "${AWS_REGION}" || true

echo "== Deleting CloudWatch log group =="
aws logs delete-log-group --log-group-name "/aws/lambda/${FUNCTION_NAME}" --region "${AWS_REGION}" || true

echo "== Detaching and deleting IAM role ${ROLE_NAME} =="
aws iam detach-role-policy \
  --role-name "${ROLE_NAME}" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole || true
aws iam delete-role --role-name "${ROLE_NAME}" || true

echo "== Local state =="
echo "Remove local incident/audit records with: rm -rf .safefix_state"
echo "Cleanup complete."
