# Ember 起始工程

复制本目录，在副本中使用 Python 3.12 标准库执行下列命令。无需安装依赖，运行期间不读取网络或其他项目。

```sh
python3 -I -B engine.py < sample.json
python3 -B test_base.py
```

第一条命令从标准输入读取一份 JSON，在标准输出写入一份结果。也可在同一目录中用 `from engine import run` 直接传入请求字典。第二条命令运行关闭优化时的回归测试。

样例累加 4、3、2、1，返回 10 并发射一次 total 事件。优化关闭时有 5 次普通调用，峰值深度为 6。可调低 limit 来观察溢出。

起始版本已支持全部表达式和普通调用，暂时忽略 optimize，tailcalls 固定为 0，sites 为空。测试不校验 sites 的具体内容。请依照题面补齐静态诊断、字节码与执行器，保留现有回归测试。完成后，上例关闭优化时还应给出两条调用点记录。将 optimize 改为 true 且 limit 改为 1 时，应仍返回 10，峰值深度为 1，5 次调用均为尾调用。

答卷只需修改 `engine.py`，可另加 `notes.md` 与 `test.py`。新增测试用 `python3 -B test.py` 运行。
