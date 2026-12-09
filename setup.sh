#!/usr/bin/env bash
set -euo pipefail

IMAGE="ghcr.io/swegu/fundabot_estates_beta:latest"
SERVICE_NAME="funda-koop-bot-beta"

prompt() {
  local message="$1"
  local default="${2:-}"
  local reply=""
  if [[ -n "$default" ]]; then
    printf "%s [%s]: " "$message" "$default" >/dev/tty
  else
    printf "%s: " "$message" >/dev/tty
  fi
  IFS= read -r reply </dev/tty
  printf "%s" "${reply:-$default}"
}

prompt_secret() {
  local message="$1"
  local reply=""
  printf "%s: " "$message" >/dev/tty
  IFS= read -r -s reply </dev/tty
  printf "\n" >/dev/tty
  printf "%s" "$reply"
}

echo "============================================"
echo "  Funda Koop Bot v2.0 (Beta) — Quick Setup"
echo "============================================"
echo "Installs as a separate container (${SERVICE_NAME}) so it can run"
echo "side-by-side with the stable version (use a separate Telegram bot token)."
echo ""

# 1. Verify Docker & Docker Compose
if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker is not installed. Install Docker first: https://docs.docker.com/get-docker/" >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Error: 'docker compose' plugin is not available. Please install Docker Compose v2." >&2
  exit 1
fi

# 2. Choose installation directory
INSTALL_DIR="$(prompt "Installation directory" "./fundabot_estates_beta")"
mkdir -p "$INSTALL_DIR/data"
# Ensure the container's non-root appuser can write SQLite WAL files to ./data
chmod 777 "$INSTALL_DIR/data"
cd "$INSTALL_DIR"

# 3. Write docker-compose.yml inline (self-contained, works on private repos too)
if [[ ! -f docker-compose.yml ]]; then
  echo ""
  echo "Creating docker-compose.yml..."
  cat > docker-compose.yml <<EOF
services:
  ${SERVICE_NAME}:
    image: ${IMAGE}
    container_name: ${SERVICE_NAME}
    restart: unless-stopped
    env_file:
      - .env
    volumes:
      - ./data:/data
EOF
fi

# 4. Interactive configuration for .env
WRITE_ENV="y"
if [[ -f .env ]]; then
  echo ""
  WRITE_ENV="$(prompt ".env already exists. Overwrite it? (y/N)" "N")"
fi

WEB_PORT="0"
if [[ "${WRITE_ENV,,}" == "y" || "${WRITE_ENV,,}" == "yes" ]]; then
  echo ""
  echo "--- Step 1: Telegram Bot ---"
  echo "Create a bot with @BotFather on Telegram (/newbot) and paste the token below."
  echo "(If running alongside the stable bot, create a second bot token so they don't conflict.)"
  TELEGRAM_BOT_TOKEN=""
  while [[ -z "$TELEGRAM_BOT_TOKEN" ]]; do
    TELEGRAM_BOT_TOKEN="$(prompt_secret "Telegram Bot Token (input hidden)")"
    if [[ -z "$TELEGRAM_BOT_TOKEN" ]]; then
      echo "Bot token is required. Please paste your token from @BotFather."
    fi
  done

  echo ""
  echo "--- Step 2: Access Control (Optional) ---"
  echo "Send /start to @userinfobot on Telegram to find your numeric Chat ID."
  echo "Leave blank to allow any Telegram user, or enter comma-separated IDs (e.g. 123456789)."
  ALLOWED_CHAT_IDS="$(prompt "Allowed Telegram Chat IDs" "")"

  echo ""
  echo "--- Step 3: Polling Behavior ---"
  POLL_INTERVAL_SECONDS="$(prompt "Poll interval in seconds (600 = every 10 minutes)" "600")"
  NOTIFY_ON_FIRST_RUN="$(prompt "Send alerts for existing listings on first run? (true/false)" "false")"

  echo ""
  echo "--- Step 4: Embedded Web Dashboard (Optional) ---"
  ENABLE_WEB="$(prompt "Enable the embedded Web Dashboard? (y/N)" "N")"
  WEB_PASSWORD=""
  if [[ "${ENABLE_WEB,,}" == "y" || "${ENABLE_WEB,,}" == "yes" ]]; then
    WEB_PORT="$(prompt "Web Dashboard port" "8080")"
    WEB_PASSWORD="$(prompt_secret "Web Dashboard password (leave empty for no auth)")"
  fi

  cat > .env <<EOF
# Telegram
TELEGRAM_BOT_TOKEN=${TELEGRAM_BOT_TOKEN}
ALLOWED_CHAT_IDS=${ALLOWED_CHAT_IDS}

# Runtime
DB_PATH=/data/funda-koop-beta.sqlite3
POLL_INTERVAL_SECONDS=${POLL_INTERVAL_SECONDS}
FAVORITES_CHECK_INTERVAL_SECONDS=21600
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=${NOTIFY_ON_FIRST_RUN}
TEST_MODE=false

# Funda failure backoff
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800

# Embedded Web Dashboard (0 = disabled)
WEB_HOST=0.0.0.0
WEB_PORT=${WEB_PORT}
WEB_PASSWORD=${WEB_PASSWORD}
EOF
  chmod 600 .env
  echo "Saved .env (permissions 600)."
else
  WEB_PORT="$(grep -E '^WEB_PORT=' .env 2>/dev/null | cut -d= -f2 || echo "0")"
fi

# 5. Expose Web Dashboard port via docker-compose.override.yml if enabled
if [[ -n "$WEB_PORT" && "$WEB_PORT" != "0" ]]; then
  cat > docker-compose.override.yml <<EOF
services:
  ${SERVICE_NAME}:
    ports:
      - "${WEB_PORT}:${WEB_PORT}"
EOF
  echo "Enabled port ${WEB_PORT} in docker-compose.override.yml."
else
  rm -f docker-compose.override.yml
fi

# 6. Pull latest beta image & start container
echo ""
echo "Pulling ${IMAGE} and starting Funda Koop Bot (Beta)..."
docker compose pull
docker compose up -d

echo ""
echo "============================================"
echo "  Funda Koop Bot v2.0 (Beta) is running!"
echo "============================================"
echo "Next steps:"
echo "  1. Open your beta bot in Telegram and send /start"
echo "  2. Choose your language, set your filters, and tap 'Start monitoring'"
if [[ -n "$WEB_PORT" && "$WEB_PORT" != "0" ]]; then
  echo "  3. Open the Web Dashboard at: http://localhost:${WEB_PORT}"
fi
echo ""
echo "Useful commands (from $(pwd)):"
echo "  docker compose logs -f         # View live logs"
echo "  docker compose restart         # Restart the beta bot"
echo "  docker compose pull && docker compose up -d   # Update to latest beta"
