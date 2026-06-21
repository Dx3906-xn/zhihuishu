"""
考试自动化核心逻辑 - 截图 → LLM → 答题
"""

import io
import json
import re
import time
import random
from pathlib import Path
from typing import Optional

from PIL import Image

from src.config import Config
from src.browser import BrowserManager
from src.llm_client import LLMClient


class ExamAutomation:
    """核心刷题引擎"""

    # 常见选择器（按需调整）
    SELECTORS = {
        "question_container": [
            ".question-wrapper",
            ".exam-question",
            ".topic-item",
            ".mastery-question",
            "[class*='question']",
            "[class*='topic']",
            "li.topic-list",
        ],
        "question_text": [
            ".question-title",
            ".topic-title",
            ".subject",
            "[class*='title']",
            "h3",
            ".stem",
        ],
        "options": [
            ".option-item",
            ".answer-item",
            "[class*='option']",
            "label.radio",
            "label.checkbox",
            ".topic-option",
            "li.option",
        ],
        "next_button": [
            ".next-btn",
            ".next-question",
            "button:has-text('下一题')",
            "button:has-text('下一')",
            "[class*='next']",
        ],
        "submit_button": [
            ".submit-btn",
            "button:has-text('提交')",
            "button:has-text('交卷')",
            "button:has-text('完成')",
            "[class*='submit']",
        ],
        "confirm_button": [
            ".confirm-btn",
            ".dialog-confirm",
            "button:has-text('确认')",
            "button:has-text('确定')",
        ],
    }

    OPTION_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    def __init__(self, config: Config):
        self.config = config
        self.browser = BrowserManager(config)
        self.llm = LLMClient(config)
        self.stats = {"total": 0, "answered": 0, "skipped": 0, "errors": 0}

    # ══════════════════════════════════════════
    #  主流程 - 三种启动模式
    # ══════════════════════════════════════════

    def run(self):
        """
        模式1（默认）：脚本自动启动浏览器并导航到考试页面
        （适用于自动导航能正常加载页面的情况）
        """
        self._bootstrap()
        page = self.browser.start()
        print(f"📄 正在导航到考试页面...")
        page.goto(self.config.EXAM_URL, wait_until="domcontentloaded")
        self.browser.wait_for_navigation()
        self._wait_for_login()
        self.browser.save_session()
        print()
        self._start_answering()

    def run_manual(self):
        """
        模式2：脚本启动浏览器，你手动导航到考试页面
        （适用于直接导航导致页面加载失败的情况）
        """
        self._bootstrap()
        self.browser.start_manual()
        self.browser.save_session()
        self._start_answering()

    def run_cdp(self, cdp_url: str = "http://127.0.0.1:9222"):
        """
        模式3：连接到你自己已有的 Chrome 浏览器
        （需要先以 --remote-debugging-port=9222 启动 Chrome）
        """
        self._bootstrap()
        self.browser.connect_cdp(cdp_url)
        self._start_answering()

    # ══════════════════════════════════════════
    #  引导 & 通用流程
    # ══════════════════════════════════════════

    def _bootstrap(self):
        """通用前置检查（LM Studio 连接检查）"""
        print("=" * 60)
        print("  智慧树自动刷题脚本")
        print("=" * 60)
        print()
        print("🔌 检查 LM Studio 连接...")
        if not self.llm.check_connection():
            print("❌ 请先启动 LM Studio 并加载多模态模型")
            raise SystemExit(1)
        print()

    def _start_answering(self):
        """检查页面就绪后开始答题循环，最后提交"""
        print("📝 正在等待页面就绪...")
        time.sleep(2)

        # 等待题目出现
        if not self._wait_for_questions(timeout=30):
            print("⚠️  未检测到题目，将尝试截图当前页面")
        print()

        print("📝 开始识别并答题...\n")
        self._answer_loop()
        self._handle_submit()
        self._print_stats()

    # ══════════════════════════════════════════
    #  等待登录
    # ══════════════════════════════════════════

    def _wait_for_login(self, timeout: int = 300):
        """等待用户手动完成登录"""
        page = self.browser.page
        start = time.time()

        print("⏳ 等待登录（若已缓存会话则自动跳过）...")
        print("   → 请在浏览器窗口中手动登录")
        print("   → 登录后脚本会自动检测题目\n")

        while time.time() - start < timeout:
            url = page.url

            # 检测是否已进入考试页面
            if "masteryHistory" in url or "exam" in url.lower():
                for sel in self.SELECTORS["question_container"]:
                    try:
                        if page.query_selector(sel):
                            print("✅ 已进入考试页面，检测到题目")
                            time.sleep(2)
                            return
                    except Exception:
                        pass

            # URL 不含 login 即视为已登录
            if "login" not in url.lower():
                time.sleep(3)
                for sel in self.SELECTORS["question_container"]:
                    try:
                        if page.query_selector(sel):
                            print("✅ 已检测到题目内容")
                            return
                    except Exception:
                        pass
                print("✅ 登录状态已就绪")
                return

            time.sleep(2)

        print("⚠️  登录等待超时，继续尝试...")

    def _wait_for_questions(self, timeout: int = 30) -> bool:
        """等待题目容器出现"""
        page = self.browser.page
        start = time.time()
        while time.time() - start < timeout:
            for sel in self.SELECTORS["question_container"]:
                try:
                    el = page.query_selector(sel)
                    if el and el.is_visible():
                        return True
                except Exception:
                    continue
            time.sleep(1)
        return False

    # ══════════════════════════════════════════
    #  答题主循环
    # ══════════════════════════════════════════

    def _answer_loop(self):
        """循环检测并回答题目"""
        page = self.browser.page
        max_questions = 200
        consecutive_empty = 0

        for q_idx in range(max_questions):
            print(f"\n--- 第 {q_idx + 1} 题 ---")

            # 找题目容器
            container = self._find_question_container()
            if not container:
                consecutive_empty += 1
                if consecutive_empty >= 3:
                    print("📌 连续 3 次未检测到题目，可能已答完")
                    break
                if not self._try_next_question():
                    print("📌 没有更多题目了")
                    break
                continue

            consecutive_empty = 0
            self.stats["total"] += 1

            # 截图
            screenshot = self._screenshot_question(container)
            if screenshot is None:
                self.stats["errors"] += 1
                continue

            # 保存调试截图
            self._save_debug_screenshot(q_idx, screenshot)

            # 调 LLM
            print("  🤖 正在请求本地大模型...")
            result = self.llm.ask_multimodal(screenshot)

            # 显示结果
            q_prev = (result.get("question") or "")[:60]
            ans = result.get("answer")
            expl = (result.get("explanation") or "")[:80]
            print(f"  📋 题目: {q_prev}...")
            print(f"  💡 答案: {ans}")
            if expl:
                print(f"  📖 解析: {expl}...")

            if result.get("type") == "unknown" or ans is None:
                print("  ⚠️  模型无法确定答案，跳过")
                self.stats["skipped"] += 1
                if not self._try_next_question():
                    break
                continue

            # 点击答案
            if self._click_answer(str(ans)):
                self.stats["answered"] += 1
                print("  ✅ 已选择答案")
            else:
                self.stats["errors"] += 1
                print("  ❌ 未能点击答案")

            # 模拟人类节奏
            self.browser.random_delay(
                self.config.QUESTION_INTERVAL * 0.7,
                self.config.QUESTION_INTERVAL * 1.3,
            )

            # 下一题
            if not self._try_next_question():
                print("📌 未找到下一题按钮，可能已是最后一题")
                break

        print(f"\n📊 共处理 {self.stats['total']} 题")

    # ══════════════════════════════════════════
    #  题目检测 & 截图
    # ══════════════════════════════════════════

    def _find_question_container(self):
        """找到可见的题目容器元素"""
        page = self.browser.page
        for sel in self.SELECTORS["question_container"]:
            try:
                el = page.query_selector(sel)
                if el and el.is_visible():
                    return el
            except Exception:
                continue
        # fallback
        for sel in ["[class*='content']", "main", "article"]:
            try:
                el = page.query_selector(sel)
                if el and el.is_visible():
                    return el
            except Exception:
                continue
        return None

    def _screenshot_question(self, container) -> Optional[Image.Image]:
        """截图题目区域"""
        page = self.browser.page
        try:
            time.sleep(self.config.SCREENSHOT_DELAY)
            container.scroll_into_view_if_needed()
            self.browser.random_delay(0.2, 0.5)
            raw = container.screenshot()
            img = Image.open(io.BytesIO(raw))
            if img.width < 100 or img.height < 50:
                raw = page.screenshot()
                img = Image.open(io.BytesIO(raw))
            return img
        except Exception as e:
            print(f"  ⚠️  截图失败: {e}")
            try:
                raw = page.screenshot(full_page=False)
                return Image.open(io.BytesIO(raw))
            except Exception as e2:
                print(f"  ❌ fallback 截图失败: {e2}")
                return None

    # ══════════════════════════════════════════
    #  点击答案
    # ══════════════════════════════════════════

    def _click_answer(self, answer_str: str) -> bool:
        """
        根据 LLM 返回的答案点击对应选项。
        answer_str 格式: "A", "A,C", "√", "×", "对", "错"
        """
        page = self.browser.page
        answer_str = answer_str.strip().upper()

        # 尝试按字母选择
        letters = [c.strip() for c in re.split(r"[,，、\s]+", answer_str) if c.strip()]

        clicked_any = False
        for letter in letters:
            if letter in self.OPTION_LETTERS:
                idx = self.OPTION_LETTERS.index(letter)
                opts = self._find_option_elements()
                if idx < len(opts):
                    try:
                        opts[idx].click()
                        self.browser.random_delay(0.2, 0.4)
                        clicked_any = True
                    except Exception as e:
                        print(f"  ⚠️  点击选项 {letter} 失败: {e}")
                else:
                    print(f"  ⚠️  选项 {letter} 超出范围（共 {len(opts)} 项）")
            elif letter in ("√", "✓", "对", "T", "TRUE"):
                # 判断题 - 勾选第一个/正确选项
                if self._click_judgment(True):
                    clicked_any = True
            elif letter in ("×", "✗", "错", "F", "FALSE"):
                if self._click_judgment(False):
                    clicked_any = True
            else:
                print(f"  ⚠️  无法解析答案标记: '{letter}'")

        return clicked_any

    def _find_option_elements(self):
        """获取当前可见的选项元素列表"""
        page = self.browser.page
        for sel in self.SELECTORS["options"]:
            try:
                items = page.query_selector_all(sel)
                visible = [it for it in items if it.is_visible()]
                if visible:
                    return visible
            except Exception:
                continue
        return []

    def _click_judgment(self, is_true: bool) -> bool:
        """
        点击判断题的"正确/错误"选项
        尝试文字匹配，否则点击第一个或第二个选项
        """
        opts = self._find_option_elements()
        if not opts:
            return False

        # 尝试通过文字匹配
        page = self.browser.page
        target_text = "正确" if is_true else "错误"
        for sel in [
            f"text='{target_text}'",
            f"text={target_text}",
            f"button:has-text('{target_text}')",
            f"label:has-text('{target_text}')",
        ]:
            try:
                el = page.query_selector(sel)
                if el and el.is_visible():
                    el.click()
                    return True
            except Exception:
                continue

        # fallback: true=第一个选项, false=第二个
        idx = 0 if is_true else 1 if len(opts) > 1 else 0
        try:
            opts[idx].click()
            return True
        except Exception:
            return False

    # ══════════════════════════════════════════
    #  翻页 & 提交
    # ══════════════════════════════════════════

    def _try_next_question(self) -> bool:
        """尝试点击下一题按钮"""
        page = self.browser.page
        for sel in self.SELECTORS["next_button"]:
            try:
                btn = page.query_selector(sel)
                if btn and btn.is_visible() and btn.is_enabled():
                    btn.click()
                    self.browser.random_delay(0.5, 1.0)
                    self.browser.wait_for_navigation(timeout=10000)
                    return True
            except Exception:
                continue
        return False

    def _handle_submit(self):
        """查找并点击提交按钮"""
        page = self.browser.page
        print("\n🔍 查找提交按钮...")

        for sel in self.SELECTORS["submit_button"]:
            try:
                btn = page.query_selector(sel)
                if btn and btn.is_visible():
                    print(f"📤 点击 [{sel}] 提交...")
                    btn.click()
                    self.browser.random_delay(0.5, 1.0)

                    # 确认对话框
                    for confirm_sel in self.SELECTORS["confirm_button"]:
                        try:
                            confirm = page.query_selector(confirm_sel)
                            if confirm and confirm.is_visible():
                                confirm.click()
                                print("✅ 已确认提交")
                                return
                        except Exception:
                            continue
                    return
            except Exception:
                continue

        print("  未找到提交按钮，可能已自动提交")

    # ══════════════════════════════════════════
    #  辅助方法
    # ══════════════════════════════════════════

    def _save_debug_screenshot(self, idx: int, img: Image.Image):
        """保存截图到本地（调试用）"""
        try:
            save_dir = self.config.SCREENSHOTS_DIR
            save_dir.mkdir(parents=True, exist_ok=True)
            path = save_dir / f"question_{idx:03d}.jpg"
            img.save(path, "JPEG", quality=80)
        except Exception:
            pass  # 截图非必需，静默忽略

    def _print_stats(self):
        """输出答题统计"""
        print("\n" + "=" * 60)
        print("  答题统计")
        print("=" * 60)
        print(f"  总题数:   {self.stats['total']}")
        print(f"  已答题:   {self.stats['answered']}")
        print(f"  已跳过:   {self.stats['skipped']}")
        print(f"  错误:     {self.stats['errors']}")
        if self.stats["total"] > 0:
            rate = self.stats["answered"] / self.stats["total"] * 100
            print(f"  答题率:   {rate:.1f}%")
        print()