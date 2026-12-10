# 报告与验证证据

[English](README.md) | 简体中文 · [项目首页](../README.zh-CN.md)

本目录保存技术报告，以及支持已发布模型和系统结果的证据。完整研究可先阅读 PDF，再通过
下表定位具体指标和原始记录。

| 文件 | 内容 |
|---|---|
| [CloudGuard_Technical_Report.pdf](CloudGuard_Technical_Report.pdf) | 排版后的最终技术报告 |
| [technical_report.html](technical_report.html) | 可编辑的报告源文件，使用相对路径引用图表 |
| [RESULTS.md](RESULTS.md) | 训练方法、验证集比较及留出测试评估 |
| [metrics.json](metrics.json) | 检测指标、切分数量、环境版本及模型校验值 |
| [data_source.json](data_source.json) | 数据镜像、记录数量及已记录的 SHA-256 |
| [test_evaluation.png](test_evaluation.png) | 留出测试集的 Precision–Recall 曲线与混淆矩阵 |
| [cloud_smoke.json](cloud_smoke.json) | 20 条精选交易的云端集成验证 |
| [failure_handling.json](failure_handling.json) | 畸形记录拒绝、重试耗尽、SQS 证据及后续正常记录 |
| [figures/](figures/) | 架构图及四张系统实验图 |

系统原始计时与每轮汇总位于 [experiments/runs/](../experiments/runs/)，
[实验指南](../experiments/README.md)说明测量定义与局限。

## 重新生成

在仓库根目录、训练依赖环境中执行：

```bash
# 使用已发布实验数据重新生成 figures/。
python scripts/make_figures.py
```

报告 HTML 使用相对路径引用这些图表，可在浏览器中阅读或打印；更新报告时，请保持 PDF 与
HTML 内容一致。

`python scripts/train.py` 另行生成模型评估产物和本地 CSV。云端验证器在新测试成功后覆盖
`cloud_smoke.json`。运行前保留已发布证据，运行后检查模型校验值和报告数字的变化。

## 结果解释

检测指标来自冻结模型在完整时序测试集上的评估。Smoke 样本人为富集，仅验证集成；失败证据
记录一次畸形交易注入。系统实验每种配置仅运行一次，延迟依据日志中的写入完成时间，而非
表内 `processed_at` 字段。
