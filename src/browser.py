"""
浏览器管理 - Playwright 封装，含反检测措施
"""

import json
import re
import time
import random
from pathlib import Path
from typing import Optional

from playwright.sync_api import (
    sync_playwright,
    Browser,
    BrowserContext,
    Page,
    TimeoutError as PwTimeout,
)

from src.config import Config


class BrowserManager:
    """管理 Playwright 浏览器实例，自动处理登录态缓存"""

    def __init__(self, config: Config):
        self.config = config
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._connected_via_cdp = False

    # ── 反检测 User-Agent ──
    _USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )

    # ── 反检测视图尺寸 ──
    _VIEWPORT = {"width": 1920, "height": 1080}

    # ── 地理位置（国内） ──
    _GEOLOCATION = {"latitude": 39.9042, "longitude": 116.4074}  # 北京

    def start(self) -> Page:
        """启动全新的 Playwright 浏览器"""
        self._playwright = sync_playwright().start()

        self._browser = self._playwright.chromium.launch(
            headless=self.config.HEADLESS,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )

        self._context = self._browser.new_context(
            user_agent=self._USER_AGENT,
            viewport=self._VIEWPORT,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            geolocation=self._GEOLOCATION,
            permissions=["geolocation"],
        )

        self._inject_anti_detect()
        self._try_load_session()

        self._page = self._context.new_page()
        self._setup_route_blocking()

        return self._page

    def start_manual(self) -> Page:
        """
        启动浏览器但不自动导航到考试页面。
        用户打开浏览器后自行登录并进入考试页面，然后按回车通知脚本接管。
        """
        self._playwright = sync_playwright().start()

        self._browser = self._playwright.chromium.launch(
            headless=self.config.HEADLESS,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )

        self._context = self._browser.new_context(
            user_agent=self._USER_AGENT,
            viewport=self._VIEWPORT,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            geolocation=self._GEOLOCATION,
            permissions=["geolocation"],
        )

        self._inject_anti_detect()
        self._try_load_session()

        self._page = self._context.new_page()
        self._setup_route_blocking()

        # 打开一个空白页或智慧树首页，让用户自行导航
        self._page.goto("about:blank")

        print()
        print("=" * 60)
        print("  🖥️  浏览器已启动（非无头模式）")
        print()
        print("  请在浏览器窗口中：")
        print("  1. 自行登录智慧树/知到账号")
        print("  2. 手动导航到考试/掌握度检测页面")
        print("  3. 确保题目已显示在页面上")
        print()
        input("  ✅ 准备好后，按 Enter 键让脚本接管... ")
        print("=" * 60)
        print()

        return self._page

    def connect_cdp(self, cdp_url: str = "http://127.0.0.1:9222") -> Page:
        """
        连接到用户已有的 Chrome 浏览器（需以 --remote-debugging-port=9222 启动）。
        这是最真实的方案——用你自己的浏览器，所有登录态都保留。
        """
        self._playwright = sync_playwright().start()

        print(f"🔗 正在连接到 Chrome（{cdp_url}）...")
        try:
            self._browser = self._playwright.chromium.connect_over_cdp(cdp_url)
        except Exception as e:
            print(f"❌ 连接失败: {e}")
            print()
            print("💡 请先关闭所有 Chrome 窗口，然后用以下命令重新启动 Chrome：")
            print()
            print('   "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"')
            print("       --remote-debugging-port=9222")
            print()
            print("   或运行脚本提供的快捷命令：python main.py --chrome-launch")
            print()
            raise

        # 获取已有的页面（或创建新标签页）
        contexts = self._browser.contexts
        if contexts:
            self._context = contexts[0]
            pages = self._context.pages
            if pages:
                self._page = pages[0]
            else:
                self._page = self._context.new_page()
        else:
            self._context = self._browser.new_context()
            self._page = self._context.new_page()

        self._connected_via_cdp = True
        print(f"✅ 已连接到 Chrome（当前页面: {self._page.url}）")
        print()

        # 如果当前页面已经是考试页面，用户确认后直接开始
        if "zhihuishu" in self._page.url:
            input("  ✅ 如果已进入考试页面，请按 Enter 开始答题... ")
        else:
            input("  ✅ 请在浏览器中手动进入考试页面，然后按 Enter 开始... ")

        return self._page

    @staticmethod
    def print_chrome_launch_command():
        """打印用调试模式启动 Chrome 的命令"""
        print("=" * 60)
        print("  以调试模式启动 Chrome：")
        print()
        print("  方法1：关闭所有 Chrome，然后运行：")
        print()
        print('    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"')
        print("        --remote-debugging-port=9222")
        print()
        print("  方法2：如果上面的命令不起作用，试试：")
        print()
        print("    start chrome --remote-debugging-port=9222")
        print()
        print("  启动后登录智慧树并进入考试页面")
        print("  然后在新终端运行：python main.py --cdp")
        print("=" * 60)

    # ── 内部工具 ──

    def _inject_anti_detect(self):
        """注入反检测脚本"""
        if self._context is None:
            return
        self._context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            window.chrome = { runtime: {} };
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (params) => (
                params.name === 'notifications'
                    ? Promise.resolve({ state: 'denied' })
                    : originalQuery(params)
            );
        """)

    def _setup_route_blocking(self):
        """拦截非必要资源"""
        if self._page is None:
            return
        self._page.route(
            re.compile(r"\.(woff2?|ttf|eot|mp4|webm|mp3|m4a|ogg)$"),
            lambda route: route.abort(),
        )

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("浏览器未启动，请先调用 start()/start_manual()/connect_cdp()")
        return self._page

    @property
    def context(self) -> BrowserContext:
        if self._context is None:
            raise RuntimeError("浏览器未启动")
        return self._context

    # ── 会话管理 ──

    def _try_load_session(self):
        """尝试加载缓存的登录会话"""
        session_path = Path(self.config.SESSION_FILE)
        if session_path.exists():
            try:
                with open(session_path, "r") as f:
                    storage = json.load(f)
                self._context.add_cookies(storage.get("cookies", []))
                print("✅ 已加载缓存的登录会话")
            except Exception as e:
                print(f"⚠️  加载会话缓存失败: {e}")

    def save_session(self):
        """保存当前登录会话到文件"""
        if self._context is None or self._connected_via_cdp:
            return
        try:
            cookies = self._context.cookies()
            with open(self.config.SESSION_FILE, "w") as f:
                json.dump({"cookies": cookies}, f)
            print("✅ 已保存登录会话")
        except Exception as e:
            print(f"⚠️  保存会话失败: {e}")

    # ── 等待 & 人工模拟 ──

    @staticmethod
    def random_delay(min_sec: float = 0.3, max_sec: float = 1.2):
        """随机延迟，模拟人类操作节奏"""
        time.sleep(random.uniform(min_sec, max_sec))

    def wait_and_click(self, selector: str, timeout: int = 10000) -> bool:
        """等待元素出现后点击，返回是否成功"""
        try:
            self.page.wait_for_selector(selector, timeout=timeout)
            self.random_delay(0.2, 0.5)
            self.page.click(selector)
            return True
        except PwTimeout:
            return False

    def wait_for_navigation(self, timeout: int = 30000) -> bool:
        """等待页面加载完成"""
        try:
            self.page.wait_for_load_state("networkidle", timeout=timeout)
            return True
        except PwTimeout:
            return False

    # ── 关闭 ──

    def close(self):
        """关闭浏览器，释放资源"""
        if self._connected_via_cdp:
            # CDP 模式不关闭浏览器，只断开连接
            self._page = None
            self._context = None
            self._browser = None
            if self._playwright:
                try:
                    self._playwright.stop()
                except Exception:
                    pass
            self._playwright = None
            return

        if self._context:
            try:
                self._context.close()
            except Exception:
                pass
        if self._browser:
            try:
                self._browser.close()
            except Exception:
                pass
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None