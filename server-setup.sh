#!/bin/bash
# ============================================================
# OpenCrawl 云服务器一键初始化脚本
# 适用于 Ubuntu 20.04 / 22.04 / Debian 11+
# 用法: bash server-setup.sh
# ============================================================
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

REPO_URL="https://github.com/DH808/DH808.git"
BRANCH="claude/opencraw-deployment-setup-Hs9S6"
APP_DIR="/opt/opencrawl"

echo -e "${BLUE}"
echo "  ___                  _____                    _ "
echo " / _ \ _ __   ___ ___|  __ \___ _ __ __ ___      __| |"
echo "| | | | '_ \ / _ \ '_ \ |   / _ \ '__/ _\` \ \ /\ / / |"
echo "| |_| | |_) |  __/ | | | |__| (_) | | | (_| |\ V  V /| |"
echo " \___/| .__/ \___|_| |_|_____\___/|_|  \__,_| \_/\_/ |_|"
echo "      |_|                                               "
echo -e "${NC}"
echo -e "${GREEN}=== OpenCrawl 云服务器初始化脚本 ===${NC}"
echo ""

# ──────────────────────────────────────────────
# 1. 安装 Docker
# ──────────────────────────────────────────────
echo -e "${YELLOW}[1/6] 安装 Docker...${NC}"

if command -v docker &>/dev/null; then
    echo -e "${GREEN}Docker 已安装: $(docker --version)${NC}"
else
    apt-get update -qq
    apt-get install -y -qq ca-certificates curl gnupg lsb-release

    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
        | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg

    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
      https://download.docker.com/linux/ubuntu \
      $(lsb_release -cs) stable" \
      > /etc/apt/sources.list.d/docker.list

    apt-get update -qq
    apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin

    systemctl enable docker
    systemctl start docker
    echo -e "${GREEN}Docker 安装完成${NC}"
fi

# ──────────────────────────────────────────────
# 2. 安装 Python 和 pip
# ──────────────────────────────────────────────
echo -e "\n${YELLOW}[2/6] 检查 Python3...${NC}"
if ! command -v python3 &>/dev/null; then
    apt-get install -y -qq python3 python3-pip
fi
echo -e "${GREEN}Python: $(python3 --version)${NC}"

# ──────────────────────────────────────────────
# 3. 克隆 / 更新代码
# ──────────────────────────────────────────────
echo -e "\n${YELLOW}[3/6] 获取代码...${NC}"

if [ -d "$APP_DIR/.git" ]; then
    echo "  仓库已存在，拉取最新代码..."
    git -C "$APP_DIR" fetch origin "$BRANCH"
    git -C "$APP_DIR" checkout "$BRANCH"
    git -C "$APP_DIR" reset --hard "origin/$BRANCH"
else
    echo "  克隆仓库..."
    git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

echo -e "${GREEN}代码已就绪: $APP_DIR${NC}"

# ──────────────────────────────────────────────
# 4. 配置 .env
# ──────────────────────────────────────────────
echo -e "\n${YELLOW}[4/6] 配置环境变量...${NC}"

if [ ! -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env.example" "$APP_DIR/.env"
fi

# 如果脚本在运行时传入了 API Key，自动写入
if [ -n "$OPENAI_API_KEY" ]; then
    sed -i "s|^OPENAI_API_KEY=.*|OPENAI_API_KEY=$OPENAI_API_KEY|" "$APP_DIR/.env"
    echo -e "${GREEN}OPENAI_API_KEY 已写入 .env${NC}"
else
    # 交互式输入
    CURRENT_KEY=$(grep "^OPENAI_API_KEY=" "$APP_DIR/.env" | cut -d'=' -f2)
    if [ "$CURRENT_KEY" = "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" ] || [ -z "$CURRENT_KEY" ]; then
        echo ""
        echo -e "${RED}请输入你的 OpenAI API Key:${NC}"
        read -r -s INPUT_KEY
        if [ -n "$INPUT_KEY" ]; then
            sed -i "s|^OPENAI_API_KEY=.*|OPENAI_API_KEY=$INPUT_KEY|" "$APP_DIR/.env"
            echo -e "${GREEN}API Key 已写入${NC}"
        else
            echo -e "${YELLOW}跳过，之后可以手动编辑: $APP_DIR/.env${NC}"
        fi
    else
        echo -e "${GREEN}OPENAI_API_KEY 已配置${NC}"
    fi
fi

# ──────────────────────────────────────────────
# 5. 启动 Docker 服务
# ──────────────────────────────────────────────
echo -e "\n${YELLOW}[5/6] 启动 Docker 服务...${NC}"
cd "$APP_DIR"

docker compose pull --quiet
docker compose up -d

# 等待 PostgreSQL 就绪
echo "  等待 PostgreSQL 就绪..."
MAX_WAIT=30
COUNT=0
until docker compose exec -T postgres pg_isready -U "${POSTGRES_USER:-postgres}" &>/dev/null 2>&1; do
    COUNT=$((COUNT + 1))
    if [ $COUNT -ge $MAX_WAIT ]; then
        echo -e "${RED}PostgreSQL 启动超时，检查日志: docker compose logs postgres${NC}"
        exit 1
    fi
    echo -n "."
    sleep 2
done
echo ""
echo -e "${GREEN}Docker 服务已全部就绪${NC}"

# ──────────────────────────────────────────────
# 6. 安装 Python 依赖
# ──────────────────────────────────────────────
echo -e "\n${YELLOW}[6/6] 安装 opencrawl Python 包...${NC}"
pip3 install opencrawl -q
echo -e "${GREEN}opencrawl 安装完成${NC}"

# ──────────────────────────────────────────────
# 完成
# ──────────────────────────────────────────────
SERVER_IP=$(curl -s ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')

echo ""
echo -e "${GREEN}╔══════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║           部署完成！                         ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  Kafka UI 监控:   ${BLUE}http://$SERVER_IP:9000${NC}"
echo -e "  PostgreSQL:      ${BLUE}$SERVER_IP:5432${NC}"
echo -e "  Kafka Broker:    ${BLUE}$SERVER_IP:9092${NC}"
echo ""
echo -e "  运行示例爬虫:"
echo -e "  ${YELLOW}cd $APP_DIR && python3 crawler_example.py${NC}"
echo ""
echo -e "  停止服务:  ${YELLOW}cd $APP_DIR && docker compose down${NC}"
echo -e "  查看日志:  ${YELLOW}cd $APP_DIR && docker compose logs -f${NC}"
echo ""
