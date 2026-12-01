# CloudGuard

CSE4207 云计算与大数据应用课程项目：近实时信用卡欺诈检测原型，以及一次"把分类器放进托管流式
流水线后，时间到底花在哪"的测量研究。

```
replay.py  →  Kinesis Data Stream  →  Lambda 推理  →  DynamoDB  →  Streamlit 看板
(留出测试集回放)   1 shard，24 小时      python3.12，    结果表       本地只读
                                      128 MB，batch 10    │
                                           │              └─ 失败批次 → SQS
                                     离线训练的 JSON 模型
```

**流里跑的是留出历史交易的回放，不是实时流量。** 到达时序由回放工具产生。所有结果描述的是本系统
在本配置下的行为，不是生产性能承诺。

## 主要结果

**检测质量**（冻结模型，按时间切分的留出测试集，自然类别比例）：
Precision 94.23%、Recall 66.22%、F1 0.778、AP 0.747、ROC-AUC 0.982 ——
74 条欺诈检出 49、漏检 25、误报 3。详见 [reports/RESULTS.md](reports/RESULTS.md)。

**系统性能**（每档 3,000 条交易，各跑 1 轮）：

| 指标 | 数值 |
|---|---|
| 吞吐天花板 | **23.5 条/秒**，输入 50 到 100 条/秒之间完全平坦 |
| 10 条/秒时的云内延迟 | p50 1.02 s、p95 1.27 s |
| 模型推理 | **0.038 ms** 中位数 —— 占每条耗时的 0.09% |
| DynamoDB 写入 | 39.7 ms 中位数 —— 占每条耗时的 **93%** |
| 新执行环境的首次写入 | 约 7.0 s（boto3 懒加载） |

瓶颈是 handler 逐条写表，不是模型。完整分析和图表见 [experiments/README.md](experiments/README.md)
和 [reports/CloudGuard_Technical_Report.pdf](reports/CloudGuard_Technical_Report.pdf)。

## 快速开始

需要 Python 3.12+ 和 `curl`，在仓库根目录执行。

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_data.py      # 下载并校验 SHA-256
python scripts/train.py              # 切分、训练、选模型、导出、一致性校验
python -m unittest discover -s tests -v
python scripts/replay.py --limit 5   # 本地推理，不接触 AWS
```

`models/model.json` 已入库，快速验证推理不需要数据集：

```bash
python -c 'import json; from cloudguard.inference import Predictor; print(Predictor().predict(json.load(open("models/example_transaction.json"))["features"]))'
```

`train.py` 会覆盖 `models/model.json`、`models/example_transaction.json`、`reports/metrics.json`
和 `reports/test_evaluation.png`。跑之前先记下当前模型的 SHA-256，跑完检查 `git diff`——不同
Python 构建的浮点末位差异会改变哈希，但不改变任何指标。

## 仓库结构

| 路径 | 内容 |
|---|---|
| [cloudguard/inference.py](cloudguard/inference.py) | 纯标准库推理，不依赖 numpy 和 scikit-learn |
| [cloudguard/lambda_handler.py](cloudguard/lambda_handler.py) | Kinesis handler：校验、推理、写表、部分批次失败、阶段计时 |
| [scripts/download_data.py](scripts/download_data.py) | 下载并校验数据集 |
| [scripts/train.py](scripts/train.py) | 去重、按时间切分、训练、选择、导出、一致性校验 |
| [scripts/replay.py](scripts/replay.py) | Producer：每轮唯一 ID、`PutRecords` 批量、重试、实测 TPS |
| [scripts/package_lambda.py](scripts/package_lambda.py) | 打包 3.9 KB 部署 ZIP |
| [scripts/verify_deployment.py](scripts/verify_deployment.py) | 20 条交易的云端 smoke 验证 |
| [scripts/collect_run.py](scripts/collect_run.py) | 关联 CloudWatch 阶段日志与结果表，输出分位数 |
| [scripts/check_score_range.py](scripts/check_score_range.py) | 确认分数不低于 DynamoDB 数值下限 |
| [scripts/make_figures.py](scripts/make_figures.py) | 从实验数据生成报告图表 |
| [scripts/build_infrastructure.py](scripts/build_infrastructure.py) | 生成 CloudFormation 模板 |
| [infra/](infra/README.zh-CN.md) | CloudFormation 模板 —— **已编写但从未部署** |
| [dashboard/](dashboard/README.zh-CN.md) | 只读 Streamlit 结果看板 |
| [experiments/](experiments/README.md) | 实验结果、逐条原始计时、方法说明 |
| [reports/](reports/) | 指标、云端证据、图表、技术报告 |
| [models/pretrained/](models/pretrained/README.zh-CN.md) | 第三方参考模型 —— 仅归档，从未加载 |
| [tests/](tests/test_inference.py) | 9 项测试：特征顺序无关、标签泄漏拒绝、部分批次失败、重复主键、写表失败、观测字段、冷启动标记、分数钳制、写入日志 |

## 部署

被测系统是在 AWS 控制台手工创建的（`us-east-2`），代码通过 `update-function-code` 更新。
`infra/cloudformation.json` 能建出同样的拓扑，但**从未在真实账号部署过**，所以
`experiments/README.md` 里的配置是从运行中的资源读回来的，不是来自模板。

```bash
python scripts/package_lambda.py
aws lambda update-function-code --function-name FUNCTION --zip-file fileb://dist/cloudguard-lambda.zip
python scripts/verify_deployment.py --stream STREAM --table TABLE --function FUNCTION
```

函数执行角色需要：限定到该流的 Kinesis 读权限、结果表的 `dynamodb:PutItem`、失败队列的
`sqs:SendMessage`，以及 CloudWatch Logs 权限。事件源映射要开启 **ReportBatchItemFailures**，
并设置有限的重试次数和失败目的地——否则畸形记录会一直重试到过期。所有资源保持同一区域。
详见 [infra/README.zh-CN.md](infra/README.zh-CN.md)。

Kinesis **不在免费套餐内**：1 个预置 shard 无论有没有流量都持续计费。演示结束后记得删除。

## 跑一轮实验

```bash
python scripts/replay.py --csv data/processed/test.csv --stream STREAM --region us-east-2 \
       --limit 3000 --rate 10 --batch-size 10 --run-id e1-baseline-r1
python scripts/collect_run.py --run-id e1-baseline-r1 --label "E1 baseline"
python scripts/make_figures.py
```

`replay.py` 把发送端统计写到 `experiments/runs/<run_id>/producer.json`。`collect_run.py` 将其与
结构化写入日志、结果表关联，输出 `results.json`（分位数、实际批次大小、冷启动）和
`stages.json`（逐条计时）。每轮的交易 ID 都唯一，重复运行不会覆盖彼此的证据。

## 数据与实验边界

原始数据集：[ULB / Worldline](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)。
下载镜像：[TensorFlow 不平衡数据教程](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data)
使用的 CSV。来源和 SHA-256 记录在 [reports/data_source.json](reports/data_source.json)。

- `V1`–`V28` 已经过 PCA 匿名化，与 `Amount` 一起作为输入；`Time` 仅用于排序和切分；
  `Class` 是目标变量，**绝不进入推理载荷**。
- 标准化参数仅在训练集上拟合。没有 SMOTE、没有测试集平衡、没有在测试集上调阈值、
  没有看到测试结果后重新选模型。
- 分数是加权模型的输出，**不是校准过的概率**。阈值 0.999992 反映的是分数分布，
  不代表 99.999% 的置信度。
- 平凡的"全判正常"分类器在这份数据上也能达到 99.87% 准确率，所以本项目不报告 accuracy。
- `data/processed/test.csv` 是完整留出测试集，保留自然类别比例；
  `data/processed/demo_curated.csv` 是**人为富集**的 100 条演示数据（含 10 条欺诈）——
  必须标注为"精选演示"，绝不能用来声称 precision 或欺诈率。
- 只有两天的匿名历史数据。按时间评估比随机混合更真实，但无法确立生产性能或对分布漂移的鲁棒性。
- 原始数据和生成的回放 CSV 只存本地；JSON 模型和一条匿名示例交易纳入版本管理。

## 外部参考模型

两个第三方许可模型（SMOTE + 随机森林、XGBoost）归档在
[models/pretrained](models/pretrained/README.zh-CN.md)，附固定版本号、原始许可证和 SHA-256 校验。
它们**从未**被反序列化、评估、接入或部署，其上游指标不是本项目的结果。

## 参考资料

本项目独立实现标准 scikit-learn 基线并在自己的划分上重新训练，不加载任何第三方训练好的
pickle 或 joblib 文件。

- [ULB 欺诈检测实践手册 —— 基线建模](https://fraud-detection-handbook.github.io/fraud-detection-handbook/Chapter_3_GettingStarted/BaselineModeling.html) —— 方法学参考，其数字基于不同的数据和划分。
- [TensorFlow：不平衡数据分类](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data) —— 数据集镜像与验证/测试分离方法。
- [AWS Lambda 与 Kinesis 集成](https://docs.aws.amazon.com/lambda/latest/dg/with-kinesis.html) 及[部分批次失败报告](https://docs.aws.amazon.com/lambda/latest/dg/services-kinesis-batchfailurereporting.html)。
- [scikit-learn LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html) · [RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html)

English version: [README.md](README.md)
