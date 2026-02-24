"""
OpenCrawl 示例脚本 - 使用 OpenAI 进行内容分析
运行前确保已执行 setup.sh 并填写 .env 中的 OPENAI_API_KEY
"""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()


def check_env():
    required = ["OPENAI_API_KEY", "POSTGRES_CONNECTION_STRING", "KAFKA_BROKERS"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise EnvironmentError(
            f"缺少环境变量: {', '.join(missing)}\n"
            "请先复制 .env.example 为 .env 并填写真实值"
        )


async def main():
    check_env()

    try:
        from opencrawl import OpenCrawl
    except ImportError:
        print("opencrawl 未安装，请运行: pip install opencrawl")
        return

    # 初始化 OpenCrawl
    crawler = OpenCrawl(
        postgres_connection_string=os.getenv("POSTGRES_CONNECTION_STRING"),
        kafka_brokers=os.getenv("KAFKA_BROKERS", "localhost:9092"),
        kafka_topic=os.getenv("KAFKA_TOPIC", "opencrawl_urls"),
        content_analyzer_config={
            "provider": "openai",
            "api_key": os.getenv("OPENAI_API_KEY"),
            "model": "gpt-4o-mini",        # 成本较低，适合批量分析
            "max_tokens": 1000,
            "max_concurrency": int(os.getenv("LLM_MAX_CONCURRENCY", "5")),
        },
    )

    # 要爬取的 URL 列表
    urls = [
        "https://www.example.com",
        "https://news.ycombinator.com",
    ]

    print(f"开始爬取 {len(urls)} 个 URL...\n")

    results = await crawler.process_urls(
        user_id="demo_user",
        thread_id="demo_thread_001",
        urls=urls,
    )

    # 打印结果
    print("=" * 60)
    print("爬取结果")
    print("=" * 60)
    for result in results:
        url = result.get("url", "未知")
        success = result.get("success", False)
        status = "成功" if success else "失败"
        print(f"\n[{status}] {url}")
        if success:
            print(f"  标题:    {result.get('title', 'N/A')}")
            print(f"  摘要:    {result.get('summary', 'N/A')[:100]}...")
            print(f"  主题:    {', '.join(result.get('topics', []))}")
        else:
            print(f"  错误:    {result.get('error', '未知错误')}")
    print("\n" + "=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
