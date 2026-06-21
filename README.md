# 智慧树自动刷题脚本 🎯

基于 **Playwright 截图 + LM Studio 本地多模态大模型** 的智慧树（知到）自动刷题工具。

## 原理

绕过 API 反爬加密层，模拟真人操作：

```
Playwright 打开浏览器 → 截图题目 → 发送给本地多模态大模型
→ 模型分析答案 → 自动点击选项 → 下一题
```

## 环境要求

- **Python 3.10+**
- **LM Studio**（已加载多模态模型，如 Qwen-VL、LLaVA、InternVL 等）
- Windows / macOS / Linux

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. 配置

```bash
# 复制配置模板
cp .env.example .env
```

编辑 `.env` 文件，填写你的考试页面 URL：

```ini
# LM Studio 地址（默认即可）
LM_STUDIO_URL=http://localhost:1234/v1

# 考试页面 URL（从浏览器地址栏复制）
EXAM_URL=https://ai-smart-course-student-pro.zhihuishu.com/masteryHistory/...
```

### 3. 启动 LM Studio

1. 打开 LM Studio
2. 加载一个多模态模型（如 `Qwen-VL`、`LLaVA`、`InternVL2` 等）
3. 启动本地服务器（默认端口 1234）

### 4. 运行

```bash
python main.py
```

脚本会自动启动浏览器并导航到考试页面，你只需**手动登录一次**，之后脚本会缓存会话自动处理。

### 其他命令

```bash
# 仅测试 LM Studio 连接
python main.py --check

# 直接指定 URL（覆盖 .env）
python main.py --url https://...

# 无头模式运行
python main.py --headless
```

## 项目结构

```
zhihuishu-auto/
├── main.py                 # 入口脚本
├── src/
│   ├── config.py           # 配置管理
│   ├── browser.py          # Playwright 浏览器管理 + 反检测
│   ├── llm_client.py       # LM Studio API 客户端
│   └── exam_automation.py  # 刷题核心逻辑
├── screenshots/            # 运行截图缓存（可忽略）
├── session.json            # 登录会话缓存（自动生成）
├── .env                    # 本地配置（不提交到 Git）
├── .env.example            # 配置模板
└── requirements.txt        # Python 依赖
```

## 支持题型

- ✅ **单选题** — 识别选项字母并点击
- ✅ **多选题** — 支持 `A,B,C` 格式，依次点击
- ✅ **判断题** — 支持 `√/×`、`对/错`、`T/F`
- ✅ **掌握度检测（masteryHistory）**
- 🔄 **填空题** — 基础支持

## 反检测措施

- 隐藏 `webdriver` 特征
- 随机人类操作延迟
- 真实 User-Agent 和视口
- 时区/语言/地理位置模拟
- 登录会话缓存，避免重复登录

## ⚠️ 注意事项

1. **仅供学习交流使用**，请勿滥用
2. 答题正确率取决于本地模型的推理能力
3. 建议在你的 LM Studio 中使用较强的多模态模型以获得更好效果
4. 如果选择器不匹配，可能需要根据实际页面调整 `exam_automation.py` 中的 `SELECTORS`

## 自定义

### 调整答题节奏

在 `.env` 中调整：

```ini
SCREENSHOT_DELAY=0.5    # 截图前等待（秒）
ANSWER_DELAY=0.8         # 点击答案后等待
QUESTION_INTERVAL=1.0    # 题目间间隔
```

### 适配不同页面

如果默认选择器不匹配，编辑 `exam_automation.py` 中的 `SELECTORS` 字典，根据实际页面 DOM 调整 CSS 选择器。

## License

MIT