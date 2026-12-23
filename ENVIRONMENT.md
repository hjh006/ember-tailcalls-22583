# 运行环境与复验说明

用 Debian GNU/Linux 13 (trixie) x86_64 和 CPython 3.12.16 测试。要求 Linux、CPython 3.12 和可写当前目录及临时目录，文本使用 UTF-8。源文件采用 LF，evidence/depth.csv 保留标准库 CSV 写出的 CRLF。下载或检出时请保留原字节及三个零字节输出文件。不依赖 pip 或第三方包。使用预装解释器，不随包分发系统、解释器和其他工具。按独立目录交付，未配置 Harbor、容器镜像或远程平台。

1. 从干净目录运行 README 的两条主命令，或从其他可写目录执行 `python3 /path/to/verify.py --all`。不要在 evidence/ 目录内生成新报告。
2. 输入摘要在 tests/frozen.json 中，运行前后都核验。starter 的测试与评分表不得改写。种子 4103 起，连续生成 14 个有限语法树，配合固定的 36 个样例。标准运行共 13 个核心、27 个边界、10 个关闭优化对照。
3. 每份实现复制到新的临时目录，用全新 Python 进程运行命令行样例、接口批次和各测试集。runner 在同一进程对每份请求执行两次，并核对 JSON 类型、原输入和重复性。每个子进程超时限制为 60 秒，和题内物理栈上限分开计算。
4. --all 正常退出 0。参考解失败、对照不成立或外加答卷未通过行为测试时退出 1。环境、参数、文件范围或冻结输入不符时退出 2。异常终止时请勿沿用旧报告。
5. 外加答卷时除了基础文件只允许两个新增文本文件。避免把本机缓存、虚拟环境、隐藏文件或 Git 元数据放在答卷目录中。--candidate 只接受可信答卷。只用静态摘要无法识别写死答案，必须结合补丁和代码审阅。
6. 主报告中的变体测试通过 `python3 -B -` 从标准输入读取原测试文件，避免故意失败的回溯包含本机临时目录。正常参考解、试做和起始版的自测均直接按文件运行。命令行样例使用 `python3 -I -B engine.py < sample.json`。

## 可选的物理帧复核

~~~sh
python3 -I -B tests/frame_probe.py
~~~

该脚本只针对当前参考解。使用 Python 剖析钩子在互调程序读取局部变量时直接观察 frame 列表，随后撤销钩子。在此固定路径每次进入互调函数都要读参。观察 10001 次调用时优化开、关的峰值分别为 1 和 10002。再用 tracemalloc 在无事件、无逃逸闭包的受控样本里测量 run 阶段的 Python 跟踪分配，涵盖编译，不含构造输入。它不测进程 RSS，也不承诺任意闭包或大整数程序内存恒定。原始数据见 evidence/probe.stdout。

## 可选的补丁复验

可直接复制答案文件，不必安装补丁工具。若已有 GNU patch，可在全新目录重放，以下命令从包根目录开始。将 solution 改为 trial 可验证试做补丁。

~~~sh
out=$(mktemp -d)
cp -R starter/. "$out/"
patch -d "$out" -p1 < solution/answer.patch
cmp "$out/engine.py" solution/engine.py
cmp "$out/test.py" solution/test.py
cmp "$out/notes.md" solution/notes.md
(cd "$out" && python3 -B test_base.py && python3 -B test.py)
~~~

报告内的 unittest 计时、临时运行的跟踪内存值可能变化。逐案 request、expected、actual、首差、分数、拦截结果和 depth.csv 才是确定性比较目标。
