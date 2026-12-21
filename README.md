# 劳动者维权助手

面向普通劳动者的 Windows 桌面工具，把「发生了什么、有什么证据、处理到哪一步、接下来做什么」放在同一块界面上。

**开源地址：<https://github.com/Aixdlikaros/workright-assistant>　·　当前版本 v4.1.0（GPL-3.0）**

> 交接给其他人维护？先看 [docs/14-项目交接文档.md](docs/14-项目交接文档.md)。

[![tests](https://github.com/Aixdlikaros/workright-assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/Aixdlikaros/workright-assistant/actions/workflows/tests.yml)
[![python](https://img.shields.io/badge/python-3.11-blue)](https://www.python.org/downloads/)
[![license](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![platform](https://img.shields.io/badge/platform-Windows-lightgrey)]()

![维权日历](shots/calendar-classic_white-1440x900.png)

---

## 这个软件解决什么问题

劳动仲裁的败诉，很多时候不是没理，而是三件小事没做好：

1. **期限算错**。仲裁时效、举证期限、起诉期限各算各的起算点，错一天就没了。网上的说法互相矛盾，没人告诉你哪条对应你的情况。
2. **证据散落**。微信截图在手机里、工资条在邮箱里、考勤记录在公司系统里。真到开庭，才发现缺最关键那一张。
3. **文书不会写**。仲裁申请书写什么、主张多少钱、依据哪条，第一次经历的人完全摸不到门。

这个软件不替你做决定，它做三件事：**把期限算清楚并说清依据、把证据按待证事实归位、把文书按你的实际情况填好**。

数据全部留在你自己电脑上。不联网、不注册、不上传、不接入任何 AI 接口。

---

## 三条不可逾越的底线

这是整个项目的设计前提，也是代码审查时最该看的部分。

### 1. 不编造期限

缺少事实时，界面只显示「信息不足，暂不能准确计算」，不会给一个看起来合理但可能错的日期。

每个计算结果都必须带齐六项：**依据条文、来源链接、起算日、计算方式、特殊情况、是否需要人工确认**。法定期限、机构要求、自己计划的日期三类分开标注，不会混成一个「截止日」。

> 对应实现：`app/core/deadline.py` · 测试：`tests/test_deadline.py`

### 2. 不编造事实

你口述的内容，不会被软件写成「已证明的事实」。信息分五层呈现：

| 层次 | 含义 |
|---|---|
| 你的陈述 | 你说过，但没有书面材料 |
| 有证据支持 | 已关联到具体证据文件 |
| 待补证据 | 这类主张通常需要材料，你还没提供 |
| 系统判断 | 按规则推导出来的结论，附推导过程 |
| 待确认 | 软件判断不了，需要你自己核实 |

生成的文书里，未落实的部分用 `【待填写】`、`【待确认】（暂无关联证据）` 显式标出，不会替你编一个数字填进去。

> 对应实现：`app/core/analysis.py`、`app/core/documents.py` · 测试：`tests/test_documents.py`、`tests/test_analysis_calc.py`

### 3. 不动原始证据

导入只做复制，记录 SHA-256；改说明不改文件；删记录不删文件。备份包带逐文件校验清单，恢复前先做快照。

> 对应实现：`app/core/backup.py` · 测试：`tests/test_backup.py`

---

## 功能

**维权日历**
自绘月历画布，不是一堆卡片堆出来的。事件、期限、提醒落在同一条时间轴上。三类期限用不同视觉标记区分，一眼能看出哪天必须动手。

**劳动问题**
每个争议点独立建档：主张什么、依据哪条、现在进行到哪一步。右侧时间线只显示当前这个问题的事件，不被其他事项干扰。

**证据资料**
按待证事实归档，不按文件类型归档——开庭时法官按事实问，不按文件后缀问。导入时自动算 SHA-256，改说明不影响原件。

**维权知识**
随程序附带的条文与流程说明，每条注明出处和链接。查得到原文，不用信二手解读。

**文书生成**
仲裁申请书、民事起诉状等，按你填的实际情况生成，未落实处标 `【待填写】`。导出的 Word 可以直接改。

**系统托盘**
到期提醒以系统通知弹出，同一天同一条只提醒一次，不骚扰。

<details>
<summary>更多截图（五个主题 + 各页面 + 弹窗）</summary>

| 劳动问题 | 证据资料 |
|---|---|
| ![劳动问题](shots/issues-classic_white-1440x900.png) | ![证据资料](shots/evidence-classic_white-1440x900.png) |

| 维权知识 | 设置 |
|---|---|
| ![维权知识](shots/knowledge-classic_white-1440x900.png) | ![设置](shots/settings-classic_white-1440x900.png) |

五套主题（同一套令牌驱动，换主题不换布局）：

![石墨主题](shots/calendar-graphite-1440x900.png)

</details>

---

## 安装运行

### 方式一：直接用 exe

从 [Releases](https://github.com/Aixdlikaros/workright-assistant/releases) 下载 `WorkRightsAssistant-v4.1.0.exe`，双击即可，不需要装 Python。

> 首次启动需要 5～10 秒（单文件要解压，杀毒软件还会扫一遍），期间没有窗口是正常的。
>
> 如果双击只弹一个蓝色 SmartScreen 警告框，点「更多信息」→「仍要运行」，或先执行 `Unblock-File .\WorkRightsAssistant-v4.1.0.exe`。

### 方式二：从源码跑

```bash
git clone https://github.com/Aixdlikaros/workright-assistant.git
cd workright-assistant
python -m pip install -r requirements.txt
python run.py
```

需要 Python 3.11+。

### 数据存在哪

```
%LOCALAPPDATA%\WorkRightsAssistant\
├── workright.db      业务数据库（SQLite，WAL 模式）
├── evidence\         证据原始文件（导入时复制，永不修改）
├── backups\          备份包（zip，含 SHA-256 清单）
├── exports\          导出的文书与数据
└── crash.log         启动异常记录（正常时不生成）
```

想做成绿色便携版，设环境变量 `WORKRIGHTS_HOME` 指向任意目录。

界面偏好存在注册表 `HKCU\Software\WorkRights\Assistant`（可用 `WORKRIGHTS_SETTINGS` 指向 ini 文件）。

---

## 技术架构

```
app/
├── core/            业务内核（纯 Python，不依赖界面，可单独测试）
│   ├── deadline.py    期限引擎：法定期限推算 + 依据追溯
│   ├── documents.py   文书生成：模板 + 事实占位 + 缺口标注
│   ├── analysis.py    五层陈述分析
│   ├── backup.py      备份恢复：manifest + 逐文件 SHA-256
│   ├── services.py    业务服务层
│   ├── models.py      数据模型（SQLAlchemy）
│   ├── db.py          引擎与增量迁移（只加列，不删列）
│   ├── calc.py        经济补偿、加班费等计算工具
│   ├── content.py     内容文件读取与校验
│   ├── portable.py    便携数据目录
│   └── dates.py       日期工具
├── ui/              界面（PySide6）
│   ├── theme.py       设计系统：令牌 + 五套预设 + QSS 生成
│   ├── calendar_view.py  自绘月历画布
│   ├── timeline.py    事件时间线
│   ├── pages/         五个页面
│   ├── dialogs/       七个弹窗
│   ├── frameless.py   无边框窗口（保留原生缩放/拖动）
│   ├── tray.py        托盘与到期提醒
│   └── widgets.py     通用控件
├── content/data/    随程序内容（条文、证据清单、地区参数，均注明出处）
└── main.py          窗口装配与导航
```

**技术选型理由**

| 选择 | 原因 |
|---|---|
| PySide6 | Windows 上单文件打包成熟，自绘控件性能够，不依赖 WebView |
| SQLite + WAL | 单机单用户，不需要服务端；WAL 让写入不阻塞读取 |
| 只做加法的迁移 | 用户数据只有一份，迁移出错就是灾难，宁可代码里处理空列 |
| 不接 AI / 不联网 | 劳动纠纷信息一旦上传就是风险，也避免模型幻觉污染法条 |
| 自绘月历 | 用 QWidget 拼卡片在 1100×720 下必然挤成一团 |

---

## 测试

```bash
python -m pytest -q          # 80 项自动化测试
python tools/acceptance.py   # 39 项真实窗口操作检查（不 mock）
python tools/record_test.py  # 同上流程并录屏（需 ffmpeg）
```

80 项测试覆盖：期限引擎、数据库与增量迁移、业务服务、备份恢复与篡改检测、文书生成（含反向断言：不得出现「均已有证据证明」这类自动结论）、情况分析、计算工具、主题系统、界面冒烟。

CI 在每次 push 时跑全套测试（`.github/workflows/tests.yml`）。

---

## 打包

```bash
python tools/make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name WorkRightsAssistant \
  --icon assets/app.ico \
  --add-data "app/content/data;app/content/data" run.py
```

产物 `dist/WorkRightsAssistant.exe`，单文件约 47 MB。

---

## 已知边界

这些是**明确不做**，不是遗漏：

- 不接入 AI、云服务、账号体系；不做 OCR
- 不自动导入旧版原型的数据（旧数据没有稳定结构，自动解析会把陈述当事实）
- 工伤、年休假等专题期限：内容层没有可靠条文原文，**宁可不给，也不推算**
- 提醒依赖系统托盘；无通知区域的环境只在应用内提示
- 数据是本机明文 SQLite，未加密（如果需要，请自行用 BitLocker 等方案保护整盘）
- 事件文本搜索仍在内存过滤，事件量特别大时会慢

更完整的清单见 [docs/07-未完成与风险.md](docs/07-未完成与风险.md)。

---

## 免责声明

本软件是**辅助记录与计算工具**，不是法律服务，不构成法律意见，不能替代执业律师。

- 软件给出的期限、金额、条文引用仅供参考，**以官方发布的法律文本和受理机构的要求为准**
- 各地仲裁委、法院的具体操作口径存在差异，提交前请自行核实
- 因使用本软件产生的任何后果，作者不承担责任
- 涉及重大权益时，请咨询当地法律援助中心（12348）或执业律师

---

## 贡献

欢迎提 Issue 和 PR，尤其是这几类：

- **条文内容补充**：某地某类争议的准确条文原文 + 官方链接（`app/content/data/`）
- **期限规则修正**：发现某类期限起算点算错，附上条文依据
- **界面与可用性**：在低分辨率、高 DPI、多显示器下的问题
- **测试用例**：把你的真实场景抽象成测试数据

代码风格：`core/` 保持无界面依赖（可单独测试），新增期限规则必须同时补测试。

---

## 许可

[GNU General Public License v3.0](LICENSE)（GPL-3.0）

**Copyright (C) 2026 Aixdlikaros**

选择 GPL-3.0 而不是宽松许可，是因为这个工具的使用者是最没有议价能力的那一方：

| 条款 | 意味着什么 |
|---|---|
| **衍生作品必须开源** | 谁都可以改，但改动后的版本必须以 GPL-3.0 继续公开。不会有人把它包装成闭源收费软件卖给你 |
| **允许商用，但商用者不能把社区锁在外面** | 律所、工会、法律援助机构都可以拿去用、可以收费服务，但代码改动要回馈上游 |
| **专利授权** | 贡献者向使用者授予专利许可，防止有人拿专利反过来卡住用户 |
| **必须保留版权与许可声明** | 转发、二次分发都不能抹掉出处 |

如果你的项目要引用本仓库的代码，衍生作品需要同样采用 GPL-3.0。

只想要条文内容（`app/content/data/` 里的法律文本、清单、地区参数）的话，那些本身来自公开的法律法规与公开信息，可以单独取用，不受本许可限制。

> 这不是法律意见。商业使用前请自行确认合规性，或咨询律师。