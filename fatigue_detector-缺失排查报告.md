# `core/fatigue_detector.py` 缺失排查报告

仓库：https://github.com/CanFlyhang/Desktop-Pixel-Pet（本地快照 `/workspace/Desktop-Pixel-Pet-fhch5bez`，已 `git fetch --unshallow`，完整历史 61 个提交）

## 一、结论

**这个文件从来没有被提交进仓库，但不是"被删除"，而是"漏传"**：2025-12-30 15:44 的那次网页上传（`4bfe892`）只上传了**被修改的 `core/float_window.py`**，而这个文件新增了一个顶层 import `from .fatigue_detector import FatigueDetector`；被依赖的新模块 `core/fatigue_detector.py` 一直留在作者本地，从未上传。8 分钟后的 README 提交又把这个模块当作"已存在"写进了文档，于是仓库呈现"文档说有、代码要它、文件却没有"的三方不一致。

后果：**任何人克隆仓库后执行 `python main.py` 都会在启动阶段直接崩溃**，与登录、商城、悬浮窗等后续操作无关。

## 二、代码里谁在引用它

全仓库只有 **1 个文件、1 处 import**，其余都是该 import 带出来的使用点：

| 位置 | 内容 | 说明 |
| --- | --- | --- |
| [core/float_window.py:18](file:///workspace/Desktop-Pixel-Pet-fhch5bez/core/float_window.py#L18) | `from .fatigue_detector import FatigueDetector` | 顶层无条件 import，所在 `try` 块之外 |
| [core/float_window.py:222-223](file:///workspace/Desktop-Pixel-Pet-fhch5bez/core/float_window.py#L221-L223) | `self.fatigue_detector = FatigueDetector()` / `.start()` | 悬浮窗 `__init__` 中无条件实例化 |
| [core/float_window.py:596](file:///workspace/Desktop-Pixel-Pet-fhch5bez/core/float_window.py#L596) | `status = self.fatigue_detector.get_status()` | 每 120ms 的 `_tick` 轮询状态 |
| [core/float_window.py:601,619,648,653,656](file:///workspace/Desktop-Pixel-Pet-fhch5bez/core/float_window.py#L596-L658) | `FatigueDetector.STATUS_FATIGUE / STATUS_NO_FACE / STATUS_NORMAL` | 三态驱动轮廓颜色与音频 |
| [core/float_window.py:669-670](file:///workspace/Desktop-Pixel-Pet-fhch5bez/core/float_window.py#L665-L670) | `self.fatigue_detector.stop()` | 关闭时停止 |

因此该模块对外需提供的最小接口是：类 `FatigueDetector`，类常量 `STATUS_NORMAL / STATUS_FATIGUE / STATUS_NO_FACE`，实例方法 `start() / stop() / get_status()`。

导入链（决定了报错发生在哪一步）：

```
main.py:11  from ui.home_view import HomeView
  └─ ui/home_view.py:8  from core.float_window import FloatWindow
       └─ core/float_window.py:18  from .fatigue_detector import FatigueDetector   ← 在此处炸
```

`main.py` 是用例文件顶部的普通 import，不是延迟导入，所以**进程启动、还没来得及建窗口就退出**。实测复现（`core/__init__.py` 为空，可单独 import）：

```
$ python3 -c "import core.fatigue_detector"
ModuleNotFoundError: No module named 'core.fatigue_detector'
```

用户看到的完整报错会以 `ModuleNotFoundError: No module named 'core.fatigue_detector'` 结尾，堆栈首帧落在 `ui/home_view.py` 的 import 行。

## 三、git 历史核查：从未存在过

核查手段与结果（覆盖 `rev-list --all` 全部 61 个提交，含远端 `origin/main`，远端只有 `main` 一个分支）：

| 检查 | 结果 |
| --- | --- |
| `git log --all --oneline -- '*fatigue_detector*'` | 无输出（该路径从未出现在任何提交中） |
| 遍历每个提交的 `git ls-tree -r` 过滤 `fatigue` | **0 条命中**（既无 `core/fatigue_detector.py`，也没有同名 `.pyc`） |
| `git log --all --diff-filter=A \| grep fatigue` | 无输出（无新增记录） |
| `git log --all -S'fatigue_detector'` | 仅 2 个提交命中，都是**文本**首次出现/变更，不是文件：<br>`4bfe892` 在 `float_window.py` 里加入 import 与三态逻辑<br>`4f11c94` 在 `README.md` 里加入该模块的说明 |
| 当前工作区 | `git status` 干净，`find . -name "*fatigue*"` 无结果 |

由此可以确定：**不存在"曾经提交、后来被删"的情况**（否则 `--diff-filter=D` 与路径历史都会留下痕迹），也不存在"只在某个分支/某个旧提交里"的情况。

关键提交时间线（2025-12-30 当天，均为网页端 "Add files via upload"）：

| 提交 | 时间 | 实际改动 |
| --- | --- | --- |
| `4bfe892` | 15:44:32 | **仅** `core/float_window.py`（+98/−1），新增 fatigue import 与三态视听反馈 |
| `643568e` | 15:45:29 | 空改动（无文件差异） |
| `bf6eefe` | 15:45:58 | **仅** `requirements.txt`（+5），加入 `mediapipe`、`opencv-python` |
| `dab8a31` | 15:47:38 | 加入 `manbo.mp3`、`where.mp3` |
| `4f11c94` | 15:52:38 | `README.md` 补文档：把 `core/fatigue_detector.py` 写进"核心模块与职责" |
| `46d3f5c` | 15:55:21 | 加入 `123.png` |

`4bfe892` 的 `--stat` 只有 1 个文件，这是"漏传"最直接的证据：改代码的人本地有 `fatigue_detector.py`（否则自己跑不起来），但网页上传时只勾选了 `float_window.py`。随后 `requirements.txt` 里出现的 `mediapipe`/`opencv-python` 也侧面说明该模块原本是**摄像头 + 人脸网格**方案。

## 四、排除 .gitignore / .gitattributes

- 仓库**没有 `.gitignore`**，也**没有 `.gitattributes`**（`ls` 直接报 No such file）。
- `git check-ignore -v fatigue_detector.py` 无输出，即无任何忽略规则命中。
- 工作区 `git status --porcelain -uall` 为空：即使文件被忽略，也会因"未跟踪"而不显示；但结合上一条可确认它不是被忽略后藏起来了。

结论：与忽略规则无关，纯粹是文件没被加入版本库。

## 五、README / 文档的说法

README 把这个模块当作"已存在且已实现"来写，且**没有任何一句提示它需要摄像头、需要 mediapipe/OpenCV**：

- [README.md:145-148](file:///workspace/Desktop-Pixel-Pet-fhch5bez/README.md#L142-L148)：`core/fatigue_detector.py：疲劳检测状态机（示例），输出三种状态`，并列出 NORMAL / FATIGUE / NO_FACE 的行为。
- [README.md:153-166](file:///workspace/Desktop-Pixel-Pet-fhch5bez/README.md#L153-L166)：疲劳检测与音频/视觉提示的完整描述，还给出 `float_window.py` 的行号锚点（这些锚点在当前文件里是能对上的，说明文档是照着有该模块的版本写的）。
- [README.md:206-225](file:///workspace/Desktop-Pixel-Pet-fhch5bez/README.md#L206-L225)：把"疲劳检测可视与音频反馈"列为 **v2.0 当前版本**的头号特性。
- [requirements.txt](file:///workspace/Desktop-Pixel-Pet-fhch5bez/requirements.txt)：`pygame / Pillow / pywin32 / mediapipe / opencv-python`，后两项只可能服务于疲劳检测，但 README 的"依赖安装"一节（[README.md:121-125](file:///workspace/Desktop-Pixel-Pet-fhch5bez/README.md#L121-L125)）只写了 `pip install pygame pillow pywin32`，两边不一致。

也就是说：文档承诺了一个 v2 核心功能，代码依赖它，而实现文件不在仓库里。

## 六、用户留言原文与它暴露的步骤

能定位到的是 Issue（不是 Discussion）：

- 编号/标题：**#33 「缺少fatigue_detector.py」**
- 链接：https://github.com/CanFlyhang/Desktop-Pixel-Pet/issues/33
- 作者：`KaiYun-Wang`（`author_association: NONE`，非协作者）
- 创建：2026-06-08T08:12:27Z，状态 open，评论 1 条
- 正文（全文，仅一行）：

  > 缺少fatigue_detector.py

- 唯一一条评论来自 `ghost` 账号（2026-06-18），内容是另一件事——指控仓库 Star 刷量（"过去 96 小时内新增了约 2431 颗星……Star 从 635 飙升到 7281，仅用了 6 天"），与本问题无关；同主题的还有 Issue #40「好家伙」。**维护者至今没有在该 issue 下回复。**

判定：用户**没有贴堆栈**，所以无法从原文读到"卡在第几步"。但结合代码可以确定只可能发生在两类动作上，且都在启动阶段：

1. `pip install -r requirements.txt`（或按 README 只装 3 个包）→ `python main.py`：导入 `ui.home_view` 时立刻 `ModuleNotFoundError`，程序根本没起来；
2. 即使绕过（例如手动注释 import），打开悬浮窗时 `FloatWindow.__init__` 第 222 行仍会因 `FatigueDetector` 未定义而失败。

另外两个可排除项：

- **打包版 exe 不受影响**：`build/TraePixelPet/`（`89b9158`，2025-12-18 16:36）早于 v2 的 `4bfe892`（12-30 15:44），该目录下 `PYZ-00.toc`、`Analysis-00.toc`、`xref-TraePixelPet.html`、`warn-TraePixelPet.txt` 里都搜不到 `fatigue`，说明打包时还没有这个功能。所以问题只影响"从源码运行"的用户。
- `__pycache__` 里也没有 `fatigue_detector.*.pyc`，与"从未存在于仓库"一致。

## 七、修法比选

| 方案 | 具体做法 | 改动量 | 修好用户报错 | 风险 / 代价 |
| --- | --- | --- | --- | --- |
| **A. 补齐文件**（推荐） | 新增 `core/fatigue_detector.py`，实现 `FatigueDetector` 与三态接口；无摄像头、无 mediapipe、初始化失败时**降级为 `STATUS_NORMAL` 并自禁用**，绝不阻塞 UI | 新增 1 个文件（约 80–120 行），`float_window.py` 无需改动 | 是，且 v2 宣称的功能真正可用 | 需要摄像头与 mediapipe；实现质量决定误报率。必须在导入期不抛异常——否则等于把崩溃从 `import` 挪到 `__init__` |
| **B. 改掉引用** | 删掉 `float_window.py:18` 的 import 与 222–223/596–670 的调用，或改成 `try/except ImportError` + 本地 `STATUS_* = "normal"/...` 常量桩 | 改 1 个文件、约 10 处 | 是，启动即恢复 | README 承诺的 v2 头号特性与 `requirements` 里的 mediapipe/opencv 全部落空，轮廓恒为绿色；等于功能回退。作为**热修**可接受，作为长期方案不合适 |
| **C. 只在 README 写明依赖/缺失** | 在 README 与 issue 回复里说明"该模块暂未提供" | 文档 1 处 | **否**，`python main.py` 仍然崩 | 用户按 README 装完依赖依旧起不来，问题只是被解释、没有被修 |

推荐 **A**，并顺带补上两处文档（否则下一个用户还会问）：

1. README「依赖安装」改成与 `requirements.txt` 一致（`pip install -r requirements.txt`），并说明"疲劳检测需要可用摄像头；无摄像头时自动降级为 NORMAL，不影响其他功能"，同时去掉/修改 `core/fatigue_detector.py：…（示例）` 里的"示例"字样或明确其状态。
2. 在 Issue #33 下回复一句结论与修复版本，把 issue 关掉。

若暂时不想引入 mediapipe（对 Python 版本挑剔，实测本机 3.13 下 `pip install mediapipe` 无可用发行版），可以先用 **A 的轻量版**：`FatigueDetector` 用线程 + 可选 mediapipe，检测不到依赖就永久返回 `STATUS_NORMAL`，接口与状态常量一次到位，后续替换实现不动调用方。这样既修了崩溃，也不必立刻绑定摄像头方案。

### 补齐时的接口约束（据此实现即可对接现有调用）

```python
class FatigueDetector:
    STATUS_NORMAL = "normal"
    STATUS_FATIGUE = "fatigue"
    STATUS_NO_FACE = "no_face"

    def start(self) -> None: ...      # 幂等，不得阻塞、不得抛异常
    def stop(self) -> None: ...       # 幂等，可重复调用（close() 里会再调一次）
    def get_status(self) -> str: ...  # 线程安全，仅返回上面三个常量之一
```

注意 `float_window.py` 的 `_tick` 每 120ms 调一次 `get_status()`，且 `close()` 通过 `hasattr` 判断后调用 `stop()`，所以这三个方法必须廉价、幂等、绝不抛异常。

## 八、本次顺带发现的遗留问题（未改动，待确认是否一并修）

- [core/float_window.py:228-229](file:///workspace/Desktop-Pixel-Pet-fhch5bez/core/float_window.py#L225-L236) 把音频路径硬编码成作者本机绝对路径 `c:\Users\lion\Desktop\Desktop-Pixel-Pet-main\manbo.mp3` / `where.mp3`，与 README 所说"项目根目录放置"不符——即使补齐检测模块，其他机器上音频也放不出来（会被 `try/except` 吞掉并打印"播放音频失败"）。
- `requirements.txt` 未约束 Python 版本，而 `mediapipe` 对版本敏感，容易变成用户的下一个报错点。
