#!/usr/bin/env python3
"""
智慧树自动刷题脚本
==================
基于 Playwright 截图 + LM Studio 本地多模态大模型

用法:
    python main.py                  # 交互式运行
    python main.py --check          # 仅检查 LM Studio 连接
    python main.py --url <URL>      # 直接指定考试 URL
"""

import argparse
import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import load_config, Config
from src.llm_client import test_llm_connection
from src.exam_automation import ExamAutomation


def print_banner():
    print(r"""
   __   _____   _____ _  _    _   _           _
   \ \ / / _ \_   _| || |  | | | |_   _  ___| |_ ___ _ __
    \ V / | | || | | || |_ | |_| | | | |/ _ \ __/ _ \ '__|
     | || |_| || | |__   _||  _  | |_| |  __/ ||  __/ |
     |_| \___/ |_|    |_|   |_| |_|\__,_|\___|\__\___|_|
    """)


def parse_args():
    parser = argparse.ArgumentParser(
        description="智慧树自动刷题脚本 — 截图 + 本地多模态大模型",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py                    # 默认从 .env 读取配置
  python main.py --check            # 只测试 LM Studio 连接
  python main.py --url https://...  # 直接指定考试链接
        """,
    )
    parser.add_argument("--check", action="store_true", help="仅检查 LM Studio 连接")
    parser.add_argument(
        "--url", type=str, default=None, help="考试页面 URL（覆盖 .env 配置）"
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="无头模式运行（不显示浏览器窗口）",
    )
    return parser.parse_args()


def main():
    print_banner()

    args = parse_args()
    config = load_config()

    # 命令行参数覆盖 .env
    if args.url:
        config.EXAM_URL = args.url
    if args.headless:
        config.HEADLESS = True

    # 仅检查连接
    if args.check:
        print("🔍 检查 LM Studio 连接...")
        if test_llm_connection(config):
            print("✅ LM Studio 连接正常")
        else:
            print("❌ LM Studio 连接失败")
            sys.exit(1)
        return

    # 检查必要配置
    missing = config.validate()
    if missing:
        print("❌ 配置缺失，请先编辑 .env 文件或使用参数指定")
        print(f"   缺失项: {', '.join(missing)}")
        print(f"\n💡 参考 {config.ROOT_DIR / '.env.example'}")
        sys.exit(1)

    # 开始刷题
    automation = ExamAutomation(config)
    try:
        automation.run()
    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断")
    except Exception as e:
        print(f"\n❌ 运行出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        automation.browser.close()

    print("👋 脚本结束\n")


if __name__ == "__main__":
    main()