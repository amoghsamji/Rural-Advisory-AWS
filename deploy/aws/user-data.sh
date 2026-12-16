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

# Secrets: SecureString parameters under $PARAM_PATH become KEY=value lines (tracing off so they stay out of the log)
set +x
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
EVOLUTION_API_URL=http://evolution-api:8080
EVOLUTION_INSTANCE_NAME=saathi
SOURCE_CHECK_ENABLED=true
SOURCE_CHECK_INTERVAL_HOURS=168
SOURCE_CHECK_REPORT_PATH=/app/storage/source_check_report.json
EOF
chmod 600 .env
EVOLUTION_API_KEY=$(grep -E '^EVOLUTION_API_KEY=' .env | cut -d= -f2-)
set -x

# WhatsApp gateway: Evolution API + its Postgres on a private Docker network (no public port).
# A phone is linked by QR code (officer dashboard or `python scripts/whatsapp.py qr`); the gateway posts
# messages to the app container at http://rural-advisor:8000/webhook/whatsapp over the private network.
docker network create ra-net 2>/dev/null || true
if [ -n "$EVOLUTION_API_KEY" ]; then
  docker rm -f evolution-postgres evolution-api 2>/dev/null || true
  docker run -d --name evolution-postgres --network ra-net --restart unless-stopped \
    -e POSTGRES_USER=evolution -e POSTGRES_PASSWORD=evolution -e POSTGRES_DB=evolution \
    -v evolution_pgdata:/var/lib/postgresql/data postgres:16-alpine
  set +x
  docker run -d --name evolution-api --network ra-net --restart unless-stopped \
    -e SERVER_URL=http://evolution-api:8080 -e AUTHENTICATION_API_KEY="$EVOLUTION_API_KEY" \
    -e DATABASE_ENABLED=true -e DATABASE_PROVIDER=postgresql \
    -e DATABASE_CONNECTION_URI='postgresql://evolution:evolution@evolution-postgres:5432/evolution?schema=public' \
    -e DATABASE_CONNECTION_CLIENT_NAME=evolution_exchange -e DATABASE_SAVE_DATA_INSTANCE=true \
    -e DATABASE_SAVE_DATA_NEW_MESSAGE=false -e DATABASE_SAVE_MESSAGE_UPDATE=false \
    -e DATABASE_SAVE_DATA_CONTACTS=false -e DATABASE_SAVE_DATA_CHATS=false \
    -e CACHE_REDIS_ENABLED=false -e CACHE_LOCAL_ENABLED=true -e DEL_INSTANCE=false -e LOG_LEVEL=ERROR,WARN,INFO -e LOG_BAILEYS=info \
    -v evolution_instances:/evolution/instances \
    --log-driver awslogs --log-opt awslogs-region="$REGION" --log-opt awslogs-group=/rural-advisor/evolution \
    --log-opt awslogs-create-group=true \
    evoapicloud/evolution-api:v2.3.8
  set -x
fi

docker build -t rural-advisor:latest .
docker rm -f rural-advisor 2>/dev/null || true
docker run -d --name rural-advisor --restart unless-stopped \
  --network ra-net \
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
