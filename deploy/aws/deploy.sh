#!/usr/bin/env bash
# One-shot AWS deploy for the Rural Advisor. Safe to re-run: every step checks before creating.
#
#   bash deploy/aws/deploy.sh            # create everything and launch the instance
#   bash deploy/aws/deploy.sh --redeploy # replace the instance with one built from the latest push
#   bash deploy/aws/deploy.sh --update   # rebuild the latest push on the SAME instance (keeps the database,
#                                        # the DPRs and the linked WhatsApp phone; --redeploy loses them)
#
# Creates (region ap-south-1 by default):
#   S3 bucket (private, encrypted) for DPR archive
#   SSM Parameter Store SecureStrings for secrets (from local .env)
#   IAM role + instance profile: Bedrock, Polly, S3 (that bucket), SSM params, CloudWatch Logs, Session Manager
#   Security group: HTTP 80 open, no SSH (use Session Manager)
#   EC2 t3.small on Amazon Linux 2023 + Elastic IP
#   API Gateway HTTP API: the public HTTPS URL, proxying to the instance
set -euo pipefail

APP="rural-advisor"
REGION="${AWS_REGION:-ap-south-1}"
INSTANCE_TYPE="${INSTANCE_TYPE:-t3.small}"
REPO_URL="${REPO_URL:-https://github.com/amoghsamji/Rural-Advisory-AWS.git}"
REPO_BRANCH="${REPO_BRANCH:-main}"
PARAM_PATH="/${APP}/"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ENV_FILE="$ROOT/.env"
export AWS_DEFAULT_REGION="$REGION" AWS_PAGER=""
# Git Bash on Windows: stop MSYS rewriting args like /aws/service/... into C:/Program Files/Git/...
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"
win_path() { command -v cygpath >/dev/null && cygpath -m "$1" || echo "$1"; }

log() { printf '\n==> %s\n' "$*"; }
env_val() { grep -E "^$1=" "$ENV_FILE" | head -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' | tr -d '\r'; }

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="${APP}-dprs-${ACCOUNT}-${REGION}"
log "Account $ACCOUNT, region $REGION"

# ---------- S3 ----------
log "S3 bucket $BUCKET"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  aws s3api create-bucket --bucket "$BUCKET" --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
fi
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# ---------- SSM secrets ----------
log "SSM Parameter Store secrets under $PARAM_PATH"
put_secret() { # name value
  [ -n "$2" ] || return 0
  aws ssm put-parameter --name "${PARAM_PATH}$1" --value "$2" --type SecureString --overwrite >/dev/null
  echo "   stored $1"
}
put_secret TELEGRAM_BOT_TOKEN "$(env_val TELEGRAM_BOT_TOKEN)"
put_secret GEMINI_API_KEY "$(env_val GEMINI_API_KEY)"
# Fresh random secrets for the public deployment (only created once)
for name in AUTH_SECRET_KEY DEMO_ADMIN_PASSWORD DEMO_OFFICER_PASSWORD EVOLUTION_API_KEY; do
  if ! aws ssm get-parameter --name "${PARAM_PATH}${name}" >/dev/null 2>&1; then
    put_secret "$name" "$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-20)"
  fi
done

BOT_TOKEN="$(env_val TELEGRAM_BOT_TOKEN)"
BOT_USERNAME=""
if [ -n "$BOT_TOKEN" ]; then
  BOT_USERNAME=$(curl -s "https://api.telegram.org/bot${BOT_TOKEN}/getMe" | sed -n 's/.*"username":"\([^"]*\)".*/\1/p')
fi
log "Telegram bot: @${BOT_USERNAME:-unknown}"

# ---------- IAM ----------
ROLE="${APP}-ec2-role"
log "IAM role $ROLE"
if ! aws iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
  aws iam create-role --role-name "$ROLE" --assume-role-policy-document '{
    "Version":"2012-10-17",
    "Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]
  }' >/dev/null
  aws iam attach-role-policy --role-name "$ROLE" --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
fi
aws iam put-role-policy --role-name "$ROLE" --policy-name "${APP}-app" --policy-document "{
  \"Version\":\"2012-10-17\",
  \"Statement\":[
    {\"Effect\":\"Allow\",\"Action\":[\"bedrock:InvokeModel\",\"bedrock:InvokeModelWithResponseStream\",\"bedrock:Converse\"],\"Resource\":\"*\"},
    {\"Effect\":\"Allow\",\"Action\":[\"polly:SynthesizeSpeech\"],\"Resource\":\"*\"},
    {\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:GetObject\"],\"Resource\":\"arn:aws:s3:::${BUCKET}/*\"},
    {\"Effect\":\"Allow\",\"Action\":[\"ssm:GetParametersByPath\",\"ssm:GetParameters\",\"ssm:GetParameter\"],\"Resource\":\"arn:aws:ssm:${REGION}:${ACCOUNT}:parameter/${APP}/*\"},
    {\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogGroup\",\"logs:CreateLogStream\",\"logs:PutLogEvents\",\"logs:DescribeLogStreams\"],\"Resource\":\"arn:aws:logs:${REGION}:${ACCOUNT}:log-group:/${APP}/*\"}
  ]}"
if ! aws iam get-instance-profile --instance-profile-name "$ROLE" >/dev/null 2>&1; then
  aws iam create-instance-profile --instance-profile-name "$ROLE" >/dev/null
  aws iam add-role-to-instance-profile --instance-profile-name "$ROLE" --role-name "$ROLE"
  echo "   waiting for instance profile to propagate..."
  sleep 15
fi

# ---------- Security group ----------
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 describe-security-groups --filters Name=group-name,Values="${APP}-web" Name=vpc-id,Values="$VPC" \
  --query 'SecurityGroups[0].GroupId' --output text 2>/dev/null || true)
if [ -z "$SG" ] || [ "$SG" = "None" ]; then
  SG=$(aws ec2 create-security-group --group-name "${APP}-web" --description "Rural Advisor HTTP" --vpc-id "$VPC" --query GroupId --output text)
  aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 80 --cidr 0.0.0.0/0 >/dev/null
fi
log "Security group $SG (HTTP 80 only)"

# ---------- EC2 ----------
render_user_data() { # out-file
  tr -d '\r' < "$ROOT/deploy/aws/user-data.sh" | sed -e "s|__REGION__|$REGION|" -e "s|__REPO_URL__|$REPO_URL|" -e "s|__REPO_BRANCH__|$REPO_BRANCH|" \
      -e "s|__PARAM_PATH__|$PARAM_PATH|" -e "s|__S3_BUCKET__|$BUCKET|" -e "s|__BOT_USERNAME__|$BOT_USERNAME|" \
      > "$1"
}

if [ "${1:-}" = "--update" ]; then
  INSTANCE=$(aws ec2 describe-instances --filters Name=tag:Name,Values="$APP" Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text)
  [ -n "$INSTANCE" ] && [ "$INSTANCE" != "None" ] || { echo "No running instance to update; run without --update."; exit 1; }
  log "Updating $INSTANCE in place from $REPO_BRANCH (data volumes are kept)"
  RENDERED="$ROOT/deploy/aws/.user-data.rendered.sh"
  PARAMS="$ROOT/deploy/aws/.update-params.json"
  render_user_data "$RENDERED"
  B64=$(base64 -w0 "$RENDERED")
  printf '{"commands":["echo %s | base64 -d > /root/rural-advisor-update.sh","bash /root/rural-advisor-update.sh 2>&1 | tail -n 25"],"executionTimeout":["1800"]}' "$B64" > "$PARAMS"
  CMD=$(aws ssm send-command --instance-ids "$INSTANCE" --document-name AWS-RunShellScript \
    --comment "rural-advisor in-place update" --parameters "file://$(win_path "$PARAMS")" --query Command.CommandId --output text)
  rm -f "$RENDERED" "$PARAMS"
  echo "   SSM command $CMD: pulling and rebuilding (takes a few minutes; the site stays up until the swap)"
  STATUS=Pending
  while [ "$STATUS" = Pending ] || [ "$STATUS" = InProgress ] || [ "$STATUS" = Delayed ]; do
    sleep 15
    STATUS=$(aws ssm get-command-invocation --command-id "$CMD" --instance-id "$INSTANCE" --query Status --output text 2>/dev/null || echo Pending)
    echo "   ... $STATUS"
  done
  aws ssm get-command-invocation --command-id "$CMD" --instance-id "$INSTANCE" --query StandardOutputContent --output text | tail -n 8
  [ "$STATUS" = Success ] || { echo "Update failed ($STATUS). Setup log on the box: /var/log/rural-advisor-setup.log"; exit 1; }
  log "Updated. Live: $(aws apigatewayv2 get-apis --query "Items[?Name=='${APP}'].ApiEndpoint | [0]" --output text)/"
  exit 0
fi

EXISTING=$(aws ec2 describe-instances --filters Name=tag:Name,Values="$APP" Name=instance-state-name,Values=pending,running,stopped \
  --query 'Reservations[].Instances[].InstanceId' --output text)
if [ -n "$EXISTING" ] && [ "${1:-}" != "--redeploy" ]; then
  log "Instance already exists: $EXISTING (pass --redeploy to replace it)"
  INSTANCE="$EXISTING"
else
  AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query Parameter.Value --output text)
  USER_DATA="$ROOT/deploy/aws/.user-data.rendered.sh"
  render_user_data "$USER_DATA"
  log "Launching $INSTANCE_TYPE from $AMI"
  INSTANCE=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$INSTANCE_TYPE" \
    --iam-instance-profile Name="$ROLE" --security-group-ids "$SG" \
    --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=20,VolumeType=gp3,Encrypted=true}' \
    --metadata-options HttpTokens=required,HttpEndpoint=enabled \
    --user-data "file://$(win_path "$USER_DATA")" \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$APP}]" \
    --query 'Instances[0].InstanceId' --output text)
  rm -f "$USER_DATA"
  aws ec2 wait instance-running --instance-ids "$INSTANCE"
  if [ -n "$EXISTING" ]; then
    log "Terminating old instance $EXISTING"
    aws ec2 terminate-instances --instance-ids $EXISTING >/dev/null
  fi
fi

# ---------- Elastic IP ----------
ALLOC=$(aws ec2 describe-addresses --filters Name=tag:Name,Values="$APP" --query 'Addresses[0].AllocationId' --output text)
if [ -z "$ALLOC" ] || [ "$ALLOC" = "None" ]; then
  ALLOC=$(aws ec2 allocate-address --domain vpc --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$APP}]" --query AllocationId --output text)
fi
aws ec2 associate-address --allocation-id "$ALLOC" --instance-id "$INSTANCE" --allow-reassociation >/dev/null
IP=$(aws ec2 describe-addresses --allocation-ids "$ALLOC" --query 'Addresses[0].PublicIp' --output text)
ORIGIN_HOST="ec2-${IP//./-}.${REGION}.compute.amazonaws.com"

# ---------- API Gateway (HTTPS front door) ----------
# HTTP API proxying every path to the instance's public DNS name, which follows the Elastic IP across redeploys.
API_ID=$(aws apigatewayv2 get-apis --query "Items[?Name=='${APP}'].ApiId" --output text)
if [ -z "$API_ID" ] || [ "$API_ID" = "None" ]; then
  API_ID=$(aws apigatewayv2 create-api --name "$APP" --protocol-type HTTP --query ApiId --output text)
  INTEG=$(aws apigatewayv2 create-integration --api-id "$API_ID" --integration-type HTTP_PROXY --integration-method ANY \
    --integration-uri "http://${ORIGIN_HOST}" --payload-format-version 1.0 --timeout-in-millis 30000 \
    --request-parameters 'overwrite:path=$request.path' --query IntegrationId --output text)
  aws apigatewayv2 create-route --api-id "$API_ID" --route-key '$default' --target "integrations/$INTEG" >/dev/null
  aws apigatewayv2 create-stage --api-id "$API_ID" --stage-name '$default' --auto-deploy >/dev/null
fi
API_URL=$(aws apigatewayv2 get-api --api-id "$API_ID" --query ApiEndpoint --output text)
log "API Gateway $API_ID -> http://${ORIGIN_HOST}"

log "Done. Instance $INSTANCE"
echo "   Live URL (ready in ~6-8 min while the image builds): ${API_URL}/"
echo "   Direct:  http://${ORIGIN_HOST}/  (http://${IP}/)"
echo "   Health:  ${API_URL}/health"
echo "   Logs:    CloudWatch Logs group /${APP}/app"
echo "   Shell:   aws ssm start-session --target $INSTANCE"
echo "   Officer passwords: aws ssm get-parameter --with-decryption --name ${PARAM_PATH}DEMO_ADMIN_PASSWORD --query Parameter.Value --output text"
