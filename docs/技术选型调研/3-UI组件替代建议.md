# UI 组件替代建议

> 对照对象：`app/ui/widgets.py`（466 行，26 个公开组件）、`app/ui/theme.py`（693 行）、`app/ui/frameless.py`（238 行）
> 候选：Qt 原生组件、QFluentWidgets（PySide6-Fluent-Widgets 1.11.3）
> 前提：**当前视觉设计已获用户认可，不得为了 Fluent 风格推翻它**

---

## 一、现状盘点

### 1.1 主题体系（`theme.py`，693 行）

- 令牌：`TYPE`（字号）、`RADIUS`、`SPACE`、`NEUTRAL`、`SEMANTIC`
- 5 套预设：`classic_white` / `graphite` / `sea_pine` / `serene_blue` / `soft_violet`
- 产出：`build_qss(theme) -> str`，**一个约 700 行的 QSS 字符串**，全应用 `setStyleSheet` 一次生效
- 另有 `_check_asset()` / `_chevron_asset()` 运行时生成勾选与箭头 PNG（因为 QSS 不能画矢量）

### 1.2 组件（`widgets.py`，466 行）

| 组件 | 行号 | 本质 | 判定 |
|---|---|---|---|
| `Card(QFrame)` | 46 | 圆角容器 | **C 保留** |
| `divider` / `vdivider` | 62 / 69 | 分隔线 | **C 保留** |
| `label` / `elided` | 76 / 85 | 文本 + 省略 | **C 保留** |
| `Chip(QLabel)` / `Badge` / `StatusBadge` / `Dot` / `KindDot` | 91-152 | 语义徽标 | **C 保留** |
| `button` 家族（5 个） | 153-199 | 映射到 QSS `variant` | **C 保留** |
| `Segmented(QWidget)` | 200 | 分段控件 | **C 保留**（Qt 无原生等价） |
| `SearchBox(QLineEdit)` | 240 | 搜索框 | **C 保留** |
| `EmptyState` / `PageHeader` / `SectionHeader` / `DetailRow` / `FieldLabel` | 254-357 | 页面骨架 | **C 保留** |
| `Toast(QLabel)` | 358 | 轻提示 | **C 保留**（Qt 无原生） |
| `FlowLayout(QLayout)` | 425 | 流式布局 | **B**（可用 Qt 官方示例实现，但自研已稳定） |
| `scroll_area` / `clear_layout` / `confirm` / `line_progress` | 488-560 | 工具函数 | **C 保留** |

**结论**：这 26 个组件里，**没有一个应该被 QFluentWidgets 替换**——它们全是"设计令牌的具体化"，替换等于换掉视觉语言。

---

## 二、Qt 原生就够用的部分（不需要任何第三方库）

| 场景 | 现在用什么 | Qt 原生 | 建议 |
|---|---|---|---|
| 月历网格 | 自绘 `MonthCanvas` 522 行 | `QCalendarWidget` + 重写 `paintCell()` | **A 换成原生**（详见《日历与节气最终选型》） |
| 日期选择 | 已用 `QCalendarWidget` 弹层 | 同左 | 已是最优 |
| 下拉框 / 输入框 / 多行文本 / 复选框 / 单选框 | 已用原生 | 同左 | 保持 |
| 系统托盘 | `QSystemTrayIcon`（`tray.py` 141 行） | 同左 | 保持 |
| 文件对话框 | `QFileDialog` | 同左 | 保持 |
| 进度条 | `QProgressBar`（`line_progress`） | 同左 | 保持 |
| 滚动区域 | `QScrollArea` | 同左 | 保持 |
| 表格（证据清单等） | 自建行布局 | `QTableView` + model | **暂不换**（当前行数少，自建更易控样式） |

---

## 三、QFluentWidgets 评估

### 3.1 能力（客观优点）

- 8197 star，活跃维护（2026-11-01 推送）
- 组件覆盖极全：`FluentWindow`、`NavigationBar`、`SettingCard`、`InfoBar`、`TableView`、`SwitchButton`、`SpinBox`、`Slider`、`AcrylicWindow`（亚克力/云母）
- 自带深浅色跟随（`darkdetect`）、图标库、动画
- Windows 上观感确实是"原生 Windows 11"级别

### 3.2 为什么**不建议**引入（四条硬理由）

**① 主题体系会打架（最致命）**

我们的 5 套主题靠"令牌 → 单个 QSS 字符串"实现，改一个 `accent` 全应用变色。QFluentWidgets 的控件是 `QPainter` 自绘 + 自己的 `setTheme(Theme.AUTO/LIGHT/DARK)` + 自己的 `qfluentwidgets.common.style`，**不读我们的 QSS**。引入后会出现两套并行的配色系统：新控件跟 Fluent，老控件跟令牌，深色模式下必然不一致。

**② 与现有 `frameless.py` 冲突**

它依赖 `PySideSix-Frameless-Window`，该库接管无边框窗口的拖动/缩放/阴影；我们的 `frameless.py` 已经在做同一件事，且被 `tests/test_ui.py` 的窗口几何用例覆盖。两者叠加会出现重复处理 `WM_NCHITTEST` 的问题。

**③ 视觉语言被推翻**

Fluent 的圆角、阴影、悬停高亮、字号梯度与我们现在的克制风格（小圆角、细边框、单一强调色）是两种设计。用户已认可当前设计，为"更好看"而整体替换，属于**用审美偏好推翻已验收的视觉契约**。

**④ 依赖与体积成本**

| 依赖 | 用途 | 代价 |
|---|---|---|
| `PySideSix-Frameless-Window` | 无边框窗口 | 与我们重复 |
| `darkdetect` | 系统深浅色探测 | 小，但我们的主题是手动选的 |
| `[full]` extra：`scipy`、`pillow`、`colorthief` | 取色/模糊 | **scipy 约 40–60 MB**，绝不能进 EXE |

基础安装不含 scipy，但只要有人写了 `[full]`，包体立刻膨胀。对我们 46.8 MB 的单文件 EXE 是灾难。

### 3.3 许可证

- 仓库 `LICENSE` 为 **GNU GPL v3 全文**；README 原文："licensed under GPLv3 for non-commercial project. For commercial use, please purchase a commercial license."
- 我们已是 **GPL-3.0**，所以"用 GPLv3 版本"在许可证上**没有新增义务**。
- 但要注意 README 那句"non-commercial"是**厂商的商业话术**，不是 GPLv3 的附加限制：GPLv3 本身允许商业使用，厂商卖的是"不想开源时"的例外授权。**若将来本项目要闭源分发，必须购买商业授权**——这是引入它的唯一真实许可证风险。
- Pro 版组件与 C++ 版**必须付费**，不可用。

### 3.4 结论

**分类 C：继续保留自研。**

可以借鉴的**理念**（不取代码）：`InfoBar` 的"顶部非阻塞提示"、`SettingCard` 的"标题+说明+右侧控件"三栏结构、`SwitchButton` 的开关形态。这些用我们现有的 `Toast`、`DetailRow`、`QCheckBox` 就能做出同款，且不破坏令牌体系。

---

## 四、替代建议汇总表

| 组件/模块 | 当前 | 候选 | 分类 | 理由 |
|---|---|---|---|---|
| 月历网格 | `MonthCanvas` 自绘 522 行 | `QCalendarWidget` + `paintCell` | **A** | 原生虚拟函数，直接替换，省 340 行 |
| 无边框窗口 | `frameless.py` 238 行 | `PySideSix-Frameless-Window` | **C** | 已有测试覆盖，替换收益 < 回归风险 |
| 设计令牌 + QSS | `theme.py` 693 行 | 无 | **C** | 设计契约，无替代品 |
| 26 个语义组件 | `widgets.py` | QFluentWidgets | **C** | 换掉等于换视觉语言 |
| 流式布局 | `FlowLayout` 425 | Qt 官方示例 | **B** | 自研已稳定，无需动 |
| 分段控件 | `Segmented` | QFluentWidgets `SegmentedWidget` | **C** | 引入库不值 |
| 轻提示 | `Toast` | QFluentWidgets `InfoBar` | **C** | 借用理念即可 |
| 系统托盘 | `tray.py` | 无 | **C** | 已是原生 |

---

## 五、如果将来一定要用 QFluentWidgets（备选路径）

不推荐，但如果用户明确要求 Fluent 观感，正确做法是：

1. **局部引入**：只在"设置页"这类边缘页面用 `SettingCard`，主界面保持令牌体系；
2. **先换 frameless**：让 `PySideSix-Frameless-Window` 接管窗口，删掉 `frameless.py`，避免两套并存；
3. **主题桥接**：写一层 `to_fluent_theme(our_theme)`，把 5 套令牌映射到 Fluent 的 `setThemeColor()`，否则两套配色必然打架；
4. **不要装 `[full]`**，`scipy` 会让 EXE 膨胀一倍；
5. 预留 **2–3 周**回归成本（12 个页面 + 4 个弹窗）。

**成本估算**：局部引入 ≈ 5 人日；整体替换 ≈ 15–20 人日 + 全部视觉回归重做。**收益仅为"更像 Windows 11"，不解决任何功能问题。**