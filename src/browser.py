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
        """启动浏览器，返回 Page 对象"""
        self._playwright = sync_playwright().start()

        self._browser = self._playwright.chromium.launch(
            headless=self.config.HEADLESS,
            args=[
                "--disable-blink-features=AutomationControlled",  # 隐藏自动化标识
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )

        # 创建上下文（含反检测配置）
        self._context = self._browser.new_context(
            user_agent=self._USER_AGENT,
            viewport=self._VIEWPORT,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            geolocation=self._GEOLOCATION,
            permissions=["geolocation"],
        )

        # 注入反检测脚本（隐藏 webdriver 特征）
        self._context.add_init_script("""
            // 隐藏 Playwright/webdriver 痕迹
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            // 覆盖 chrome 对象
            window.chrome = { runtime: {} };
            // 覆盖权限查询
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (params) => (
                params.name === 'notifications'
                    ? Promise.resolve({ state: 'denied' })
                    : originalQuery(params)
            );
        """)

        # 尝试加载缓存会话
        self._try_load_session()

        self._page = self._context.new_page()

        # 拦截非必要资源以加速（字体、视频、音频不影响答题）
        self._page.route(
            re.compile(r"\.(woff2?|ttf|eot|mp4|webm|mp3|m4a|ogg)$"),
            lambda route: route.abort(),
        )

        # 监听控制台错误（不阻塞）
        self._page.on("pageerror", lambda err: print(f"  [page error] {err}"))

        return self._page

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("浏览器未启动，请先调用 start()")
        return self._page

    @property
    def context(self) -> BrowserContext:
        if self._context is None:
            raise RuntimeError("浏览器未启动，请先调用 start()")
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
                # 如果 storage 有 localStorage，也恢复
                print("✅ 已加载缓存的登录会话")
            except Exception as e:
                print(f"⚠️  加载会话缓存失败: {e}")

    def save_session(self):
        """保存当前登录会话到文件"""
        if self._context is None:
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