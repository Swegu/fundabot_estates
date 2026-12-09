#!/usr/bin/env bash
set -euo pipefail

IMAGE="ghcr.io/swegu/fundabot_estates:latest"
SERVICE_NAME="funda-koop-bot"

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

echo "========================================"
echo "  Funda Koop Bot (Stable) — Quick Setup"
echo "========================================"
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
INSTALL_DIR="$(prompt "Installation directory" "./fundabot_estates")"
mkdir -p "$INSTALL_DIR/data"
chmod 777 "$INSTALL_DIR/data"
cd "$INSTALL_DIR"

# 3. Write docker-compose.yml inline (self-contained)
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

if [[ "${WRITE_ENV,,}" == "y" || "${WRITE_ENV,,}" == "yes" ]]; then
  echo ""
  echo "--- Step 1: Telegram Bot ---"
  echo "Create a bot with @BotFather on Telegram (/newbot) and paste the token below."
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

  cat > .env <<EOF
# Telegram
TELEGRAM_BOT_TOKEN=${TELEGRAM_BOT_TOKEN}
ALLOWED_CHAT_IDS=${ALLOWED_CHAT_IDS}

# Runtime
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=${POLL_INTERVAL_SECONDS}
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=${NOTIFY_ON_FIRST_RUN}
TEST_MODE=false

# Funda failure backoff
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800
EOF
  chmod 600 .env
  echo "Saved .env (permissions 600)."
fi

# 5. Pull latest stable image & start container
echo ""
echo "Pulling ${IMAGE} and starting Funda Koop Bot (Stable)..."
docker compose pull
docker compose up -d

echo ""
echo "========================================"
echo "  Funda Koop Bot (Stable) is running!"
echo "========================================"
echo "Next steps:"
echo "  1. Open your bot in Telegram and send /start"
echo "  2. Choose your language, set your filters, and tap 'Start monitoring'"
echo ""
echo "Useful commands (from $(pwd)):"
echo "  docker compose logs -f         # View live logs"
echo "  docker compose restart         # Restart the bot"
echo "  docker compose pull && docker compose up -d   # Update to latest stable"
