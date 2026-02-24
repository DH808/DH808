# OpenCrawl 本地部署指南

基于 [janhq/OpenCrawl](https://github.com/janhq/OpenCrawl) 的 Docker 本地部署配置。

## 前置要求

| 工具 | 版本要求 | 安装方式 |
|------|----------|----------|
| Docker Desktop | 最新版 | https://docs.docker.com/get-docker/ |
| Python | 3.9+ | https://www.python.org/downloads/ |
| pip | 随 Python 附带 | — |

## 快速开始

### 第一步：配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入你的 OpenAI API Key：

```
OPENAI_API_KEY=sk-你的真实密钥
```

> 在 https://platform.openai.com/api-keys 获取 API Key

### 第二步：一键启动

```bash
bash setup.sh
```

脚本会自动完成：
1. 检查 Docker / Python 依赖
2. 验证 API Key 已填写
3. 启动 PostgreSQL + Kafka 容器
4. 等待数据库就绪
5. 安装 `opencrawl` Python 包

### 第三步：运行示例爬虫

```bash
python3 crawler_example.py
```

## 服务地址

| 服务 | 地址 |
|------|------|
| Kafka UI 监控面板 | http://localhost:9000 |
| PostgreSQL | localhost:5432 |
| Kafka Broker | localhost:9092 |

## 常用命令

```bash
# 查看容器状态
docker compose ps

# 查看日志
docker compose logs -f

# 停止所有服务
docker compose down

# 停止并删除数据卷（清空所有数据）
docker compose down -v
```

## 项目文件说明

```
.
├── docker-compose.yml    # 基础设施配置（PostgreSQL + Kafka）
├── .env.example          # 环境变量模板
├── .env                  # 你的真实配置（不提交到 git）
├── setup.sh              # 一键部署脚本
├── crawler_example.py    # 示例爬虫（OpenAI 分析）
└── README.md             # 本文档
```

## 故障排查

**Docker 容器启动失败**
```bash
docker compose logs postgres
docker compose logs kafka
```

**端口冲突**（如 5432 已被本地 PostgreSQL 占用）
编辑 `docker-compose.yml`，将 `"5432:5432"` 改为 `"5433:5432"`，
并同步更新 `.env` 中的 `POSTGRES_CONNECTION_STRING` 端口。

**重置所有数据**
```bash
docker compose down -v
bash setup.sh
```
