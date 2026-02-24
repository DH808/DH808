#!/bin/bash
# OpenCrawl 本地部署一键启动脚本
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}=== OpenCrawl 部署脚本 ===${NC}"

# 1. 检查依赖
echo -e "\n${YELLOW}[1/5] 检查依赖...${NC}"

if ! command -v docker &>/dev/null; then
    echo -e "${RED}错误: 未找到 docker，请先安装 Docker Desktop${NC}"
    echo "  下载地址: https://docs.docker.com/get-docker/"
    exit 1
fi

if ! command -v docker compose &>/dev/null && ! docker-compose version &>/dev/null 2>&1; then
    echo -e "${RED}错误: 未找到 docker compose${NC}"
    exit 1
fi

if ! command -v python3 &>/dev/null; then
    echo -e "${RED}错误: 未找到 python3${NC}"
    exit 1
fi

echo -e "${GREEN}依赖检查通过${NC}"

# 2. 检查 .env 文件
echo -e "\n${YELLOW}[2/5] 检查环境变量...${NC}"

if [ ! -f ".env" ]; then
    echo -e "${YELLOW}未找到 .env 文件，从模板创建...${NC}"
    cp .env.example .env
    echo -e "${RED}请编辑 .env 文件，填入你的 OPENAI_API_KEY，然后重新运行此脚本${NC}"
    echo "  命令: nano .env  或  vim .env"
    exit 1
fi

# 检查 API Key 是否已填写
source .env
if [ -z "$OPENAI_API_KEY" ] || [ "$OPENAI_API_KEY" = "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" ]; then
    echo -e "${RED}错误: .env 中的 OPENAI_API_KEY 尚未填写真实值${NC}"
    exit 1
fi

echo -e "${GREEN}环境变量检查通过${NC}"

# 3. 启动 Docker 基础设施
echo -e "\n${YELLOW}[3/5] 启动 Docker 服务（PostgreSQL + Kafka）...${NC}"

# 优先使用 docker compose，回退到 docker-compose
if command -v docker compose &>/dev/null; then
    COMPOSE_CMD="docker compose"
else
    COMPOSE_CMD="docker-compose"
fi

$COMPOSE_CMD up -d

echo -e "${GREEN}Docker 服务已启动${NC}"

# 4. 等待 PostgreSQL 就绪
echo -e "\n${YELLOW}[4/5] 等待 PostgreSQL 就绪...${NC}"
MAX_WAIT=30
COUNT=0
until $COMPOSE_CMD exec -T postgres pg_isready -U "${POSTGRES_USER:-postgres}" &>/dev/null; do
    COUNT=$((COUNT + 1))
    if [ $COUNT -ge $MAX_WAIT ]; then
        echo -e "${RED}PostgreSQL 启动超时，请检查: docker compose logs postgres${NC}"
        exit 1
    fi
    echo "  等待中... ($COUNT/$MAX_WAIT)"
    sleep 2
done
echo -e "${GREEN}PostgreSQL 已就绪${NC}"

# 5. 安装 opencrawl Python 包
echo -e "\n${YELLOW}[5/5] 安装 opencrawl Python 包...${NC}"

if python3 -c "import opencrawl" &>/dev/null 2>&1; then
    echo -e "${GREEN}opencrawl 已安装，跳过${NC}"
else
    pip3 install opencrawl
    echo -e "${GREEN}opencrawl 安装完成${NC}"
fi

echo -e "\n${GREEN}========================================${NC}"
echo -e "${GREEN}部署完成！${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo "  Kafka UI 监控面板:  http://localhost:9000"
echo "  PostgreSQL 端口:    localhost:5432"
echo "  Kafka Broker:       localhost:9092"
echo ""
echo "  运行示例爬虫:"
echo "    python3 crawler_example.py"
echo ""
echo "  查看服务状态:"
echo "    $COMPOSE_CMD ps"
echo ""
echo "  停止所有服务:"
echo "    $COMPOSE_CMD down"
