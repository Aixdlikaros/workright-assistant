# 第三方组件声明（THIRD-PARTY NOTICES）

本文件列出「劳动者维权助手」v4.0.0 实际使用与随程序分发的第三方组件。
清单依据是 `requirements.txt`、`requirements-dev.txt`，以及打包进 `dist\劳动者维权助手.exe`
的实际内容——**不是整台开发机的 pip 列表**。

本项目自身以 **GPL-3.0** 发布，见仓库根目录 `LICENSE`。

---

## 一、运行时依赖（随 EXE 分发）

| 组件 | 版本 | 许可证 | 版权 |
|---|---|---|---|
| PySide6-Essentials (Qt for Python) | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Copyright (C) The Qt Company Ltd. |
| shiboken6 | 6.12.0 | 同上 | Copyright (C) The Qt Company Ltd. |
| SQLAlchemy | 2.1.9 | MIT | Copyright (C) Michael Bayer |
| python-docx | 1.2.0 | MIT | Copyright (c) Steve Canny |
| lxml | 6.2.1 | BSD-3-Clause | Copyright (c) lxml authors |
| typing_extensions | 4.16.0 | PSF-2.0 | Copyright (c) Python Software Foundation |
| platformdirs | 4.16.0 | MIT | Copyright (c) tox-dev |

### Qt 模块（EXE 内实际包含）

| 动态库 | 许可证 |
|---|---|
| Qt6Core.dll / Qt6Gui.dll / Qt6Widgets.dll / Qt6Network.dll / Qt6Svg.dll / Qt6PrintSupport.dll | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |

本项目选择以 **GPL-3.0** 使用 Qt（本项目自身即为 GPL-3.0，二者兼容）。
完整对应源码可从 <https://download.qt.io/official_releases/qt/6.12/6.12.0/single/> 获取
（`qt-everywhere-src-6.12.0.tar.xz`）。

---

## 二、构建期依赖（不随程序分发）

| 组件 | 版本 | 许可证 | 说明 |
|---|---|---|---|
| PyInstaller | 6.22.3 | GPL-2.0-or-later，附「打包例外」条款 | 允许把其他许可证的程序打包为可执行文件 |
| pyinstaller-hooks-contrib | 2026.10 | Apache-2.0 | PyInstaller 钩子 |
| altgraph | 0.17.5 | MIT | PyInstaller 依赖 |
| pefile | 2024.8.26 | MIT | PyInstaller 依赖 |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause | PyInstaller 依赖 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | PyInstaller 依赖 |

---

## 三、开发期依赖（不随程序分发）

| 组件 | 版本 | 许可证 | 用途 |
|---|---|---|---|
| pytest | 9.2.0 | MIT | 自动化测试 |
| iniconfig / pluggy | 2.3.1 / 1.7.0 | MIT | pytest 依赖 |
| lunar_python | 1.5.0 | MIT | **仅用于离线生成** `app/content/data/almanac.json`，运行时不加载 |

> `lunar_python` 只在 `tools/build_almanac.py` 中导入；程序运行只读取生成好的 JSON。
> 若要重新生成历法数据，执行 `python tools/build_almanac.py`（需先装 `requirements-dev.txt`）。

---

## 四、待核实事项

| 事项 | 状态 | 说明 |
|---|---|---|
| Qt 各模块的逐模块许可证 | **待核实** | 本地仅能读到 wheel 的 METADATA（三重许可），未逐模块核对 `qt-everywhere-src` 内的 `LICENSES/` 标记 |
| GPL-3.0 分支下的「安装信息」义务（GPLv3 §6） | **待法务确认** | 桌面软件是否属于 User Product，需专业意见 |
| 将来闭源发行时的 Qt 授权 | **未决** | 若闭源需购买 Qt 商业授权 |

---

## 五、许可证全文

- GPL-3.0：<https://www.gnu.org/licenses/gpl-3.0.html>（本仓库 `LICENSE`）
- LGPL-3.0：<https://www.gnu.org/licenses/lgpl-3.0.html>
- MIT：<https://opensource.org/licenses/MIT>
- BSD-3-Clause：<https://opensource.org/licenses/BSD-3-Clause>
- Apache-2.0：<https://www.apache.org/licenses/LICENSE-2.0>
- PSF-2.0：<https://docs.python.org/3/license.html>

本项目未修改上述任何第三方组件的源代码。