# 独立模型试做记录

- 模型标识为 gpt-6.3-astra，推理档 Ultra。一次独立上下文试做。输入副本于 2026-12-23 01:28:14 UTC 准备完毕，答卷于 01:31:42 UTC 收录。时间是准备和收录的界限，不据此推算模型推理时长。
- 任务输入只有 task.md 及 starter/ 下五份文件。用新的对话上下文指定上述输入目录和独立答卷目录，要求自行实现和测试。未提供参考解、保留用例、评分结果或其他答卷。工作目录在同一主机，未实施物理隔离。没有独立服务商签名或监考证明。
- 原始输出为本目录 engine.py、test.py、notes.md，保留原样。answer.patch 由这三份文件相对 starter/ 生成，不是第二次答题。引擎 SHA-256 为 58c22e7a5f40b284283f47d5d987e7089af68d312760fd1aba75c34c67529ba8。逐项审阅见 review.json。其余记录、判定器、分数及参考解不属于作答内容。
- 运行记录在本目录 replay.stdout、replay.stderr、replay.exit 和 evidence/report.json 的 runs.trial，后者包含命令和退出码。全量独立判定用根目录的 python3 verify.py --all。按 id 检查 cases 中 expected 与 trial.actual，评分见 summary.trial。原始答卷可反复重测。重新发起模型生成不保证相同输出。
- 首次全量实测为 core 13/13、edge 27/27、legacy 10/10，旧测试 6/6，自测 10/10，无阻断。核心 40，边界 10，兼容 10。八项代码和证据审阅各 5，共 40，合计 100/100。后 40 分为 AI 辅助逐项审阅，复评者可保留不同意见。一次强模型成功不足以推断其他模型通过率。
