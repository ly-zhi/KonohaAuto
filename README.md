# Konoha-Auto · 火影忍者手游 日常自动化

纯外部（黑盒）方案：模拟器截图 → 文字/元素识别 → 场景判定 → 点击执行。
不读内存、不改包、不注入进程，仅覆盖 PvE 日常。

## 一、环境要求

| 项 | 要求 |
|---|---|
| 系统 | Windows 10 / 11 |
| Python | 3.11 及以上（建议 3.12 / 3.13） |
| 模拟器 | 雷电 LDPlayer 等，**分辨率必须 1280×720** |
| adb | 用模拟器自带的 `adb.exe`，路径写入 `config/settings.yaml` 的 `adb_path` |
| 游戏 | 已登录，停在主城或可返回主城的页面（只需点登录进入游戏后弹窗不用管直接启动脚本就行） |

## 二、安装

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`run_daily.bat` 会优先使用 `.venv\Scripts\python.exe`，找不到则回退系统 `python`。

修改 `config/settings.yaml`：

```yaml
adb_path: <你的模拟器目录>/adb.exe
serial: emulator-5554
```

注意：包内该值仍是打包机器的路径（`F:/leidian/LDPlayer14/adb.exe`），必须按本机实际位置修改，否则启动即报「未找到 adb.exe」。

## 三、启动

双击 `run_daily.bat`，按菜单选择：

| 编号 | 功能 |
|---|---|
| 1 | 跑全部 12 项 |
| 2 | 只跑活动（外卖 + 签到） |
| 3 | 只跑任务集会所 |
| 4 | 只跑丰饶之间 |
| 5 | 自选任务（逗号分隔） |
| 6 | 查看最近一次运行结果 |
| 7 | 截图当前画面（不操作游戏） |
| 8 | 集会所只识别不接取 |

命令行等价用法：

```bash
python tools/daily_runner.py
python tools/daily_runner.py --only "丰饶之间"
python tools/task_hall.py --dry
```

### 解释器探测顺序

`run_daily.bat` 启动时按下列顺序查找，并在使用前执行 `import cv2, yaml, numpy` 验证依赖：

1. `runtime\python.exe`（便携版）
2. `.venv\Scripts\python.exe`
3. `..\.venv\Scripts\python.exe`
4. `..\..\.venv\Scripts\python.exe`（本仓库位于 `GitHub\KonohaAuto` 时命中的是这一级）
5. PATH 中的 `python`

全部不可用时不会静默闪退，而是打印三种修复办法后暂停。常见报错 `ModuleNotFoundError: No module named 'cv2'` 即说明 bat 找到了 python 但该环境没装依赖。

## 四、执行的 12 项

分享 · 好友体力 · 活动（体力 + 签到）· 精英副本扫荡 · 组织祈福 · 金币招财 ·
忍者招募 · 小队突袭 · 生存挑战 · 丰饶之间 · 集会所 · 活跃宝箱

顺序在 `tools/daily_all.py` 的 `ORDER` 中定义，活跃宝箱固定最后。
「完成一关修行之路」自 2026-12-08 起暂时屏蔽（ORDER 中该行已注释，恢复只需去掉注释），任务函数仍保留。

## 五、运行结构

```
run_daily.bat
└── tools/daily_runner.py        总调度，逐项起子进程（避免推理内存累积）
    └── tools/run_one.py         单项执行器，最后一行输出 JSON 结果
        └── tools/daily_all.py   12 项任务的具体实现
```

每项任务独立进程：单项崩溃或超时不污染后续项，也可单独重跑。

## 六、安全机制

- 付费页面（充值 / 礼包 / 验证码）→ 立即停机
- 金币余额减少 → 整轮中止并记录
- 连续失败 5 次或运行超过 90 分钟 → 自动收工
- 每步要求凭证（体力变化、券消耗、祈福人数等），返回值成功但无凭证记为未执行
- 运行日志：`data/run_last.log`，逐项状态：`data/daily_state.json`

## 七、目录

```
run_daily.bat          菜单入口
requirements.txt       依赖
config/                settings / 场景签名 / 模板图 / 任务 DSL
models/detector.pt     界面元素检测权重
src/                   设备接入、OCR、导航、面板识别
tools/                 任务实现与调度
data/                  运行日志与截图（运行时生成）
```

## 八、说明与边界

- 本仓库为**去注释发布版**，源码中不含注释与文档字符串。
- `config/glyphs` 字库（27 MB）未随包提供：日常链路不依赖，仅在 `src/glyph_ocr.py` 被显式调用时需要。
- 采集图集（`data/raw`）与训练集不随包提供；首次运行会在 `data/raw/_live` 生成现场截图。
- 按单账号、低频、仅 PvE 设计；不支持多开，不提供任何规避检测的手段。

## 九、免责

自动化操作可能违反游戏用户协议，存在封号风险。本项目仅供学习与技术研究，使用后果由使用者自行承担。
