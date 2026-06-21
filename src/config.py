"""
配置管理 - 从 .env 文件加载配置
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录
ROOT_DIR = Path(__file__).resolve().parent.parent

# 加载 .env 文件（如果存在）
load_dotenv(ROOT_DIR / ".env")


class Config:
    """集中管理所有配置项"""

    # ── LM Studio ──
    LM_STUDIO_URL: str = os.getenv("LM_STUDIO_URL", "http://localhost:1234/v1")
    LM_MODEL_NAME: str = os.getenv("LM_MODEL_NAME", "")
    LM_API_KEY: str = os.getenv("LM_API_KEY", "")

    # ── 浏览器 ──
    HEADLESS: bool = os.getenv("HEADLESS", "false").lower() == "true"
    SESSION_FILE: str = os.getenv("SESSION_FILE", str(ROOT_DIR / "session.json"))

    # ── 时间控制（秒） ──
    SCREENSHOT_DELAY: float = float(os.getenv("SCREENSHOT_DELAY", "0.5"))
    ANSWER_DELAY: float = float(os.getenv("ANSWER_DELAY", "0.8"))
    QUESTION_INTERVAL: float = float(os.getenv("QUESTION_INTERVAL", "1.0"))

    # ── 考试 ──
    EXAM_URL: str = os.getenv("EXAM_URL", "")

    # ── 截图缓存目录 ──
    SCREENSHOTS_DIR: Path = ROOT_DIR / "screenshots"

    @classmethod
    def validate(cls) -> list[str]:
        """验证配置，返回缺失项列表"""
        missing = []
        if not cls.LM_STUDIO_URL:
            missing.append("LM_STUDIO_URL")
        if not cls.EXAM_URL:
            missing.append("EXAM_URL")
        return missing


def load_config() -> Config:
    """加载并验证配置"""
    missing = Config.validate()
    if missing:
        print("⚠️  以下配置项缺失，请检查 .env 文件：")
        for item in missing:
            print(f"   - {item}")
        print(f"\n💡 参考 {Config.ROOT_DIR / '.env.example'} 填写配置\n")
    return Config