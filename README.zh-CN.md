# CloudGuard

[English](README.md) | 简体中文

**基于 Amazon Kinesis、AWS Lambda 和 DynamoDB 的近实时欺诈检测原型。**

CloudGuard 是 CSE4207 云计算与大数据应用课程项目，将离线训练的信用卡欺诈分类器接入流式
处理链路，并通过本地 Streamlit 看板展示结果。项目分别评估模型检测质量、系统吞吐、延迟及
失败处理行为。

[技术报告 PDF](reports/CloudGuard_Technical_Report.pdf) ·
[报告 HTML 源文件](reports/technical_report.html) ·
[模型评估](reports/RESULTS.md) · [系统实验](experiments/README.md)

## 系统架构

![CloudGuard 架构：历史交易经 Kinesis、Lambda、DynamoDB 进入 Streamlit，失败元数据发送到 SQS](reports/figures/fig0_architecture.png)

- **离线训练：** 去除重复交易，按时间切分数据，比较逻辑回归与随机森林，将选中的模型导出为 JSON。
- **流式处理：** 回放留出交易至 Kinesis；Lambda 逐条校验、推理并写入 DynamoDB，返回失败记录供重试。
- **监控分析：** 只读看板展示交易、模型标记和处理量；通过 CloudWatch 结构化日志记录写入完成时间。

输入来自 ULB 历史交易的回放，到达时序由 producer 生成。测量结果描述本原型在已记录配置下的行为。

## 主要结果

### 检测质量

冻结后的逻辑回归模型在**时间上较晚的 56,746 条交易**上评估，其中包含 74 条欺诈，保留测试集
的自然类别比例。

| Precision | Recall | F1 | Average precision | ROC-AUC |
|---:|---:|---:|---:|---:|
| **94.23%** | **66.22%** | 0.7778 | 0.7466 | 0.9819 |

检出 49 条欺诈、漏检 25 条、误报 3 条。模型与阈值均仅使用验证集选择，详见[模型评估说明](reports/RESULTS.md)。

### 流式系统性能

共测量五种配置，**每种配置 3,000 条交易、独立运行一次**。被测部署使用单 shard、Python 3.12、
128 MB 内存和逐条串行写表。

| 测量项 | 实测结果 |
|---|---|
| 输入 50–100 条/秒、Lambda batch size 为 10 时的处理吞吐 | 约 **23.5 条/秒** |
| 输入 10 条/秒时的云内延迟 | p50 **1.02 s**，p95 **1.27 s** |
| 模型推理耗时中位数 | **0.038 ms** |
| 稳态 DynamoDB 写入耗时中位数 | **39.7 ms**，约占每条处理时间的 93% |
| 新执行环境首次写入 | 约 **7 s**，包含 SDK 懒初始化 |
| 功能验证 | 20/20 条 smoke 交易落表，畸形记录隔离已验证 |

逐条串行写表解释了实测吞吐上限。将 Lambda batch size 从 10 增至 500，吞吐仍在 21–25 条/秒
之间。详见[实验数据与分析](experiments/README.md)、[smoke 证据](reports/cloud_smoke.json)和
[失败处理证据](reports/failure_handling.json)。

## 快速开始：本地推理

在仓库根目录执行，需要 Python 3.12+。仓库自带的 JSON 模型支持直接验证，无需数据集、AWS
凭证或第三方 Python 包：

```bash
python3 -m unittest discover -s tests -v
python3 - <<'PYTHON'
import json
from pathlib import Path
from cloudguard.inference import Predictor

transaction = json.loads(Path("models/example_transaction.json").read_text())
print(Predictor().predict(transaction["features"]))
PYTHON
```

输出包含 `score`、`prediction`（`1` 表示被模型标记）和 `model_version`。九项测试覆盖输入校验、
标签泄漏、批次失败、重复主键、写表失败、计时字段、冷启动、数值下溢及写入完成日志。

## 复现训练与图表

已记录的训练环境使用 Python 3.13；依赖及环境版本见 [requirements.txt](requirements.txt) 和
[reports/metrics.json](reports/metrics.json)。下载数据还需要 `curl`。

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/download_data.py
python scripts/train.py
python scripts/replay.py --limit 5
```

训练会生成可移植模型、示例交易、评估指标与图表，以及本地回放 CSV。它会覆盖已入库的模型和
评估产物，运行前请记录模型校验值，完成后检查 `git diff`。不同环境中的浮点差异可能改变导出
模型的校验值。

使用**仓库中已有的正式实验数据**重新生成系统图表：

```bash
python scripts/make_figures.py
```

## AWS 部署与看板

[部署指南](infra/README.zh-CN.md)包含前置条件、模板部署、smoke 验证与资源清理步骤；
[看板指南](dashboard/README.zh-CN.md)说明如何将本地页面连接到已有结果表。

报告中的实验使用在 `us-east-2` 手工创建的资源。CloudFormation 模板实现了相同拓扑，但
**尚未部署验证**，其默认参数也与实测配置不同，具体差异见部署指南。预置资源可能持续产生费用；
删除不再使用的资源前，应先导出需要保留的证据。

## 运行新的实验

先生成回放 CSV 并准备可用的云端部署。替换资源占位符，使用已认证的 AWS profile，每次运行
选择新的 ID：

```bash
export AWS_PROFILE=cloudguard
export AWS_REGION=us-east-2
export AWS_DEFAULT_REGION=us-east-2
RUN_ID="trial-$(date -u +%Y%m%dT%H%M%SZ)"

python scripts/replay.py --csv data/processed/test.csv \
  --stream YOUR_STREAM --region "$AWS_REGION" --limit 3000 --rate 10 \
  --batch-size 10 --run-id "$RUN_ID"

# 等全部交易落表后，再采集结果。
python scripts/collect_run.py --run-id "$RUN_ID" --region "$AWS_REGION" \
  --table YOUR_TABLE --function YOUR_FUNCTION --label "10 TPS trial"
```

这里的 `--batch-size` 控制 **producer 发送请求的批量大小**；Lambda 事件源映射的 batch size
是另一个配置。复用运行 ID 会覆盖本地证据并复用交易主键。输出文件和采集窗口说明见
[实验文档](experiments/README.md)。

## 仓库导航

| 路径 | 用途 |
|---|---|
| [cloudguard/](cloudguard/) | 标准库推理与 Kinesis Lambda handler |
| [scripts/](scripts/) | 数据下载、训练、回放、打包、验证、采集与绘图 |
| [models/](models/README.zh-CN.md) | 部署模型、输入结构与示例交易 |
| [infra/](infra/README.zh-CN.md) | 生成的 CloudFormation 模板与部署步骤 |
| [dashboard/](dashboard/README.zh-CN.md) | 本地只读 Streamlit 看板 |
| [experiments/](experiments/README.md) | 正式性能实验与测量方法 |
| [reports/](reports/README.zh-CN.md) | 技术报告、评估、图表与云端验证证据 |
| [tests/](tests/test_inference.py) | 九项本地推理与 handler 测试 |
| [models/pretrained/](models/pretrained/README.zh-CN.md) | 带许可的第三方参考产物与固定来源 |

## 数据与评估边界

原始 [ULB / Worldline 数据集](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)包含两天的
284,807 条交易，其中 492 条欺诈。下载脚本使用
[TensorFlow 不平衡数据教程](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data)
引用的镜像；来源和已记录的 SHA-256 见 [data_source.json](reports/data_source.json)。

- 输入为 `V1`–`V28` 和 `Amount`；`Time` 用于时序切分，`Class` 不进入推理载荷。
  标准化参数仅在训练集上拟合。
- 模型按验证集 AP 选择，阈值按验证集 F1 选择；没有使用 SMOTE、测试集平衡或测试集阈值调优。
- 分数未经概率校准。约 0.999992 的阈值不表示同等置信度。全判正常也能在测试集上达到
  99.87% 准确率，因此采用 Precision、Recall、F1、AP 和 ROC-AUC 描述检测质量。
- `test.csv` 保留自然比例；`demo_curated.csv` 在 100 条中人为放入 10 条欺诈，仅供演示，
  不能据此评估 Precision 或欺诈率。
- 系统实验每种配置仅运行一次。云内延迟从 Kinesis 到达时间算至日志中的写入完成时间；
  表中的 `processed_at` 早于写入完成。
- 本项目从未加载、评估或部署第三方参考权重；其上游指标与 CloudGuard 的结果分别记录。

## 本地文件与入库范围

代码、JSON 模型、报告、图表、正式实验数据和带许可的参考产物纳入版本管理。演讲 PPT、录屏、
旧提案、笔记和零散截图统一放在被忽略的 `.local/` 目录；数据集、虚拟环境、凭证、部署 ZIP
和临时下载也不入库。

`experiments/runs/` 下的新目录默认仅保留在本地。发布前先检查内容，再将对应目录加入
[.gitignore](.gitignore) 的白名单。

## 参考资料

- [ULB 欺诈检测实践手册：基线建模](https://fraud-detection-handbook.github.io/fraud-detection-handbook/Chapter_3_GettingStarted/BaselineModeling.html)
- [TensorFlow：不平衡数据分类](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data)
- [AWS Lambda 与 Kinesis](https://docs.aws.amazon.com/lambda/latest/dg/with-kinesis.html)及[部分批次失败处理](https://docs.aws.amazon.com/lambda/latest/dg/services-kinesis-batchfailurereporting.html)
- [scikit-learn LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html) 与 [RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html)
