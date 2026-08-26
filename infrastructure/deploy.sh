#!/usr/bin/env bash
# Deploys the demo Lambda + its execution role using plain AWS CLI calls.
# No CloudFormation/CDK/Terraform dependency, on purpose, to keep the MVP's
# footprint small and easy to audit line by line.
#
# Requires: aws CLI v2, configured credentials with permission to create
# IAM roles and Lambda functions in a sandbox/dev account.
#
# Usage:
#   FUNCTION_NAME=safefix-demo AWS_REGION=us-east-1 SAFEFIX_EXPECTED=healthy-value \
#     ./deploy.sh

set -euo pipefail

FUNCTION_NAME="${FUNCTION_NAME:-safefix-demo}"
AWS_REGION="${AWS_REGION:-us-east-1}"
SAFEFIX_EXPECTED="${SAFEFIX_EXPECTED:-healthy-value}"
ROLE_NAME="${ROLE_NAME:-safefix-demo-exec-role}"

echo "== Creating IAM execution role (${ROLE_NAME}) =="
if ! aws iam get-role --role-name "${ROLE_NAME}" >/dev/null 2>&1; then
  aws iam create-role \
    --role-name "${ROLE_NAME}" \
    --assume-role-policy-document file://"$(dirname "$0")/trust-policy.json" \
    --description "Least-privilege execution role for the SafeFix demo Lambda"

  aws iam attach-role-policy \
    --role-name "${ROLE_NAME}" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

  echo "Waiting for IAM role propagation..."
  sleep 10
else
  echo "Role ${ROLE_NAME} already exists, reusing it."
fi

ROLE_ARN="$(aws iam get-role --role-name "${ROLE_NAME}" --query 'Role.Arn' --output text)"

echo "== Packaging function code =="
WORKDIR="$(mktemp -d)"
cp "$(dirname "$0")/lambda_function.py" "${WORKDIR}/"
(cd "${WORKDIR}" && zip -q function.zip lambda_function.py)

echo "== Creating/updating Lambda function (${FUNCTION_NAME}) =="
if aws lambda get-function --function-name "${FUNCTION_NAME}" --region "${AWS_REGION}" >/dev/null 2>&1; then
  aws lambda update-function-code \
    --function-name "${FUNCTION_NAME}" \
    --zip-file "fileb://${WORKDIR}/function.zip" \
    --region "${AWS_REGION}"
else
  aws lambda create-function \
    --function-name "${FUNCTION_NAME}" \
    --runtime python3.12 \
    --role "${ROLE_ARN}" \
    --handler lambda_function.handler \
    --zip-file "fileb://${WORKDIR}/function.zip" \
    --environment "Variables={SAFEFIX_EXPECTED=${SAFEFIX_EXPECTED}}" \
    --timeout 10 \
    --memory-size 128 \
    --region "${AWS_REGION}"
fi

rm -rf "${WORKDIR}"
echo "== Done. Healthy invoke test: =="
aws lambda invoke --function-name "${FUNCTION_NAME}" --region "${AWS_REGION}" /tmp/safefix-invoke.json >/dev/null
cat /tmp/safefix-invoke.json
echo
