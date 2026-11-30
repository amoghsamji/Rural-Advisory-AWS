#!/bin/bash
# EC2 first-boot script (Amazon Linux 2023). deploy.sh fills in the __PLACEHOLDERS__.
# Installs Docker, pulls the code, reads secrets from SSM Parameter Store with the instance role,
# builds the image and runs it on port 80 with logs shipped to CloudWatch Logs.
set -euxo pipefail
exec > >(tee /var/log/rural-advisor-setup.log) 2>&1

REGION="__REGION__"
REPO_URL="__REPO_URL__"
REPO_BRANCH="__REPO_BRANCH__"
PARAM_PATH="__PARAM_PATH__"
S3_BUCKET="__S3_BUCKET__"
BOT_USERNAME="__BOT_USERNAME__"

dnf install -y docker git
systemctl enable --now docker

# 2 GB swap so the image build and the embedding model fit comfortably in RAM
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile swap swap defaults 0 0' >> /etc/fstab
fi

rm -rf /opt/app
git clone --depth 1 --branch "$REPO_BRANCH" "$REPO_URL" /opt/app
cd /opt/app

# Secrets: SecureString parameters under $PARAM_PATH become KEY=value lines
: > .env
aws ssm get-parameters-by-path --region "$REGION" --path "$PARAM_PATH" --with-decryption \
  --query 'Parameters[*].[Name,Value]' --output text |
while IFS=$'\t' read -r name value; do
  echo "${name##*/}=${value}" >> .env
done
cat >> .env <<EOF
AWS_REGION=${REGION}
LLM_PROVIDER=bedrock
S3_DPR_BUCKET=${S3_BUCKET}
TELEGRAM_BOT_USERNAME=${BOT_USERNAME}
ENVIRONMENT=production
ALLOW_PUBLIC_SIGNUP=false
EOF
chmod 600 .env

docker build -t rural-advisor:latest .
docker rm -f rural-advisor 2>/dev/null || true
docker run -d --name rural-advisor --restart unless-stopped \
  -p 80:8000 \
  --env-file .env \
  -e DATABASE_URL=sqlite:////app/storage/rural_advisor.db \
  -v app_storage:/app/storage \
  -v app_dprs:/app/static/dprs \
  -v app_qdrant:/app/data/qdrant_db \
  --log-driver awslogs \
  --log-opt awslogs-region="$REGION" \
  --log-opt awslogs-group=/rural-advisor/app \
  --log-opt awslogs-create-group=true \
  rural-advisor:latest

echo "SETUP COMPLETE"
