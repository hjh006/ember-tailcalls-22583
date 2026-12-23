# Ember · 编译器功能实现挑战

为字节码虚拟机补齐尾调用消除和可观察的栈深诊断。主难点是同时保留闭包绑定、控制流和异常清理。全包只有这一题，代码和程序输入均为原创合成，使用 AI 辅助。实际来源与用途边界见 [SOURCES.md](SOURCES.md)。

## 复验者从这里开始

使用 Linux、CPython 3.12，纯标准库。解压后进入含本文件的目录。若要分发给新的答题者，只交 [task.md](task.md) 和 [starter/](starter/)，其余部分包含答案与保留测试。

~~~sh
sha256sum -c SHA256SUMS
python3 verify.py --all
~~~

第一步可用系统自带的 sha256sum 核对原件。第二步无需联网、安装、容器、服务或凭据。用普通可写目录执行，不加 -O。验证器按脚本位置读冻结输入，按当前工作目录输出 report.json 与 depth.csv，再次运行会覆盖这两份结果。随包的 [evidence/](evidence/) 是原始复现实录，不会被根目录重跑覆盖。环境和其他运行方式见 [ENVIRONMENT.md](ENVIRONMENT.md)。

| 实现 | 正确用例 | 实测结果 |
|---|---:|---|
| starter | 4 / 50 | 基础回归 6/6。关闭优化时 10 组旧语义全部保留，尚无静态点诊断。 |
| solution | 50 / 50 | 旧测 6/6，新增 9/9，行为 60/60，代码及证据审阅 40/40。 |
| mutant | 36 / 50 | 只去掉异常展开时的一行清理。即使某些返回值相同，也因事件不符而被拦截。 |
| trial | 50 / 50 | 独立模型试做。旧测 6/6，自测 10/10，行为 60/60，代码及证据审阅 40/40。 |

全量命令退出 0 表示参考解与对照组符合验证目标，包括识别错误版本。试做答卷的成败单独计入 summary.trial。行为匹配由程序计算，代码与证据分来自已记录的 AI 辅助审阅，允许审阅者独立复评。不能从一次模型成功推断题库总体难度或模型通过率。

## 核心判例

| 命令 | 实测现象 | 可定位的错误 |
|---|---|---|
| `python3 verify.py --case mutual_10000` | 偶数分支返回 19。main 启动一次再互跳一万次，10001 次尾调用，峰值 1。 | 只优化自递归或在满栈时拒绝尾调用。 |
| `python3 verify.py --case non_tail_deep` | 递归结果还要加一，返回 1500。含入口和保护层，峰值 1502，尾调用 0。 | 把有待执行算术的普通调用改成尾调用。 |
| `python3 verify.py --case swap_order` | 目标先发出 0，随后按顺序发出 8、3，返回 803。 | 过早覆盖形参或倒序求实参。 |
| `python3 verify.py --case closure_throw_10000` | 峰值 2，返回 81，发射事件夹着从内到外的两次清理。 | 帧替换破坏捕获或外层异常处理。 |
| `python3 verify.py --case cleanup_rethrow` | 正确版和变体均返回 7。变体在 `$.events[1][0]` 首次偏离。 | 只比较最终返回值而漏掉清理。 |

单例模式仍运行入口和自测，报告只收录指定的判例且不计算全量得分。`python3 verify.py --list` 列出全部编号。单例模式输出后如需全量，请重跑 --all。

### 阅读报告

- report.json 的 cases 保存唯一 id、组、完整 request、独立 expected 及每份实现的 actual、首个差异 first_diff、输入保护和重复性结果。runs 保存命令、退出码和输入来源。runner 的大段 JSON 输出逐项拆入 cases，非逐字日志。
- depth.csv 逐个静态调用点对照两侧的指令和分类。峰值和计数属于整次运行，不能按行求和。空点表示本例无静态调用。死分支有静态记录也可能一次都不执行。
- [tests/oracle.py](tests/oracle.py) 直接解释语法树，按运行时剩余工作判断能否复用帧。静态表用另一遍遍历生成，执行器不读取该表。参考解则先编译后执行字节码。两种实现不互相导入。
- [tests/frame_probe.py](tests/frame_probe.py) 可独立观察真实帧列表长度和 Python 跟踪分配峰值。注意内存随解释器和环境变化，不把单次读数当作绝对阈值。

## 在可信的新答卷上复用评分

复制干净 starter/ 到独立目录，保留起始文件结构，用答卷替换 engine.py，可加 test.py 和 notes.md。先审阅代码和变更范围。此验证器会在本机执行答卷及其测试，不提供安全沙盒。切勿直接执行未经信任的代码。

~~~sh
cp -R starter ../ember-answer
cp trial/engine.py trial/test.py trial/notes.md ../ember-answer/
python3 verify.py --all --candidate ../ember-answer
~~~

以上为复验随附答卷的例子，目标目录须事先不存在。报告的 summary.candidate 输出 60 分行为项、阻断提示及自测是否可计分，余下 40 分按 [RUBRIC.md](RUBRIC.md) 逐项审阅。没有新增测试，T1 至 T3 均为 0。不能用基准答卷的既有审阅分代替对新答卷的审阅。仅当完整行为和 [BLOCKING.md](BLOCKING.md) 都满足时才判功能合格。

## 文件导航

| 路径 | 用途 |
|---|---|
| task.md、ENVIRONMENT.md、README.md、SOURCES.md | 题面、运行环境、复现入口与来源 |
| RUBRIC.md、BLOCKING.md、verify.py | 分档、不可抵消的阻断条件与验证命令 |
| starter/README.md、starter/engine.py、starter/test_base.py、starter/sample.json、starter/SEED.txt | 初始代码、基础回归、示例、生成种子起点 |
| solution/engine.py、solution/test.py、solution/notes.md、solution/answer.patch、solution/review.json | 参考解、自测、正确性说明、补丁、逐项审阅 |
| trial/engine.py、trial/test.py、trial/notes.md、trial/answer.patch | 原样试做答卷和由此生成的补丁 |
| trial/ATTEMPT.md、trial/review.json、trial/replay.stdout、trial/replay.stderr、trial/replay.exit | 模型、输入边界、实测、评分与自测原始流 |
| tests/cases.py、tests/oracle.py、tests/runner.py、tests/frame_probe.py | 固定与生成用例、语义判定、复跑和可选观测 |
| tests/mutation.json、tests/weights.json、tests/frozen.json | 单点变异、计分参数、输入校验 |
| evidence/commands.txt、evidence/environment.txt、evidence/cases.txt | 实际命令、版本、判例清单 |
| evidence/report.json、evidence/depth.csv | 随附的完整结果和调用点对照 |
| evidence/verify.stdout、evidence/verify.stderr、evidence/verify.exit | 主验收原始输出、错误流、退出码 |
| evidence/probe.stdout、evidence/probe.stderr、evidence/probe.exit | 帧观测原始输出、错误流、退出码 |
| SHA256SUMS | 全部交付文件的 SHA-256，清单自身除外 |

空的输出流保留为零字节文件。请以固定版本和原始校验清单核对，散列不能证明发布者身份。
