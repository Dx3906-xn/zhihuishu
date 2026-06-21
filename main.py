#!/usr/bin/env python3
"""
智慧树自动刷题脚本
==================
基于 Playwright 截图 + LM Studio 本地多模态大模型

用法:
    python main.py                          # 模式1：脚本启动浏览器，自动导航（默认）
    python main.py --manual                 # 模式2：脚本启动浏览器，你手动导航到考试页
    python main.py --cdp                    # 模式3：连接你已有的 Chrome 浏览器
    python main.py --chrome-launch          # 打印启动调试 Chrome 的命令
    python main.py --check                  # 仅检查 LM Studio 连接
    python main.py --url <URL>              # 直接指定考试 URL
"""

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import load_config
from src.llm_client import test_llm_connection
from src.exam_automation import ExamAutomation
from src.browser import BrowserManager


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
三种启动模式：
  python main.py              模式1（默认）— 自动启动浏览器 → 导航 → 等待登录 → 答题
  python main.py --manual     模式2 — 启动浏览器，你手动导航到考试页，回车后答题
  python main.py --cdp        模式3 — 连接你已打开的 Chrome，确认后答题

其他命令：
  python main.py --check              仅测试 LM Studio 连接
  python main.py --chrome-launch      打印 Chrome 调试模式启动命令
  python main.py --url https://...    指定考试 URL（覆盖 .env）
  python main.py --headless           无头模式
        """,
    )
    parser.add_argument("--check", action="store_true", help="仅检查 LM Studio 连接")
    parser.add_argument(
        "--manual", action="store_true", help="模式2：启动浏览器后手动导航到考试页"
    )
    parser.add_argument(
        "--cdp",
        type=str,
        nargs="?",
        const="http://127.0.0.1:9222",
        default=None,
        metavar="CDP_URL",
        help="模式3：连接已有 Chrome（默认 http://127.0.0.1:9222）",
    )
    parser.add_argument(
        "--chrome-launch",
        action="store_true",
        help="打印 Chrome 调试模式启动命令",
    )
    parser.add_argument("--url", type=str, default=None, help="考试页面 URL（覆盖 .env）")
    parser.add_argument(
        "--headless", action="store_true", help="无头模式运行"
    )
    return parser.parse_args()


def main():
    print_banner()

    args = parse_args()
    config = load_config()

    if args.url:
        config.EXAM_URL = args.url
    if args.headless:
        config.HEADLESS = True

    # ── 仅打印 Chrome 启动命令 ──
    if args.chrome_launch:
        BrowserManager.print_chrome_launch_command()
        return

    # ── 仅检查 LM Studio 连接 ──
    if args.check:
        print("🔍 检查 LM Studio 连接...")
        if test_llm_connection(config):
            print("✅ LM Studio 连接正常")
        else:
            print("❌ LM Studio 连接失败")
            sys.exit(1)
        return

    # ── 模式3（CDP）：连接到已有 Chrome ──
    if args.cdp:
        print("🔄 模式3：连接到已有 Chrome 浏览器")
        automation = ExamAutomation(config)
        try:
            automation.run_cdp(cdp_url=args.cdp)
        except KeyboardInterrupt:
            print("\n\n⚠️  用户中断")
        except SystemExit:
            pass
        except Exception as e:
            print(f"\n❌ 运行出错: {e}")
            import traceback
            traceback.print_exc()
        finally:
            automation.browser.close()
        return

    # ── 模式2（手动导航）：用户手动进入考试页面 ──
    if args.manual:
        print("🔄 模式2：浏览器启动后请手动登录并进入考试页面")
        automation = ExamAutomation(config)
        try:
            automation.run_manual()
        except KeyboardInterrupt:
            print("\n\n⚠️  用户中断")
        except SystemExit:
            pass
        except Exception as e:
            print(f"\n❌ 运行出错: {e}")
            import traceback
            traceback.print_exc()
        finally:
            automation.browser.close()
        return

    # ── 模式1（默认）：自动导航 ──
    missing = config.validate()
    if missing:
        print("❌ 配置缺失，请先编辑 .env 文件或使用参数指定")
        print(f"   缺失项: {', '.join(missing)}")
        print(f"\n💡 参考 {config.ROOT_DIR / '.env.example'}")
        print()
        print("💡 也可以用 --manual 模式：先手动导航再答题")
        sys.exit(1)

    print("🔄 模式1：自动导航到考试页面")
    automation = ExamAutomation(config)
    try:
        automation.run()
    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断")
    except SystemExit:
        pass
    except Exception as e:
        print(f"\n❌ 运行出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        automation.browser.close()

    print("👋 脚本结束\n")


if __name__ == "__main__":
    main()