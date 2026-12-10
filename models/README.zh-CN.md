# 部署模型

[English](README.md) | 简体中文 · [项目首页](../README.zh-CN.md)

CloudGuard 部署自主训练的**类别加权逻辑回归**模型，导出为 JSON 后仅使用 Python 标准库推理。
训练时与随机森林比较，按验证集 AP 选择模型，再按验证集 F1 选择阈值，两项选择均不使用测试集结果。

## 产物说明

| 文件 | 用途 | 是否入库 |
|---|---|---|
| [model.json](model.json) | 参数、特征顺序、已拟合标准化参数、阈值和版本 | 是 |
| [example_transaction.json](example_transaction.json) | 一条匿名留出交易，不包含真实标签 | 是 |
| `model.joblib` | `scripts/train.py` 生成的训练估计器 | 否，仅存本地 |
| [pretrained/](pretrained/README.zh-CN.md) | 附原始许可的第三方参考产物 | 是，推理链路不使用 |

## 输入与输出

`features` 必须完整包含 **29 个有限数值**：模型顺序为 `V1` 至 `V28`，最后是 `Amount`。
字典顺序不影响结果，predictor 会按模型结构排序。`Time`、`Class`、缺失字段、多余字段、NaN
和无穷值都会被拒绝。模型内部应用已保存的标准化参数，调用方传入数据集原始特征值即可。

在仓库根目录执行：

```bash
python3 - <<'PYTHON'
import json
from pathlib import Path
from cloudguard.inference import Predictor

payload = json.loads(Path("models/example_transaction.json").read_text())
print(Predictor().predict(payload["features"]))
PYTHON
```

结果包含 `score`、`prediction` 和 `model_version`（`ulb-v1`）。`prediction=1` 表示分数达到
模型阈值，当前约为 **0.999991708**。分数来自加权模型，尚未校准为欺诈概率。

Kinesis 载荷还需在 `features` 外包含非空 `transaction_id`，最长 128 个字符。Producer 会补充
`run_id`、`source_id` 和 `sent_at`，用于实验追踪。

## 评估与复现

[训练结果](../reports/RESULTS.md)记录时序切分、验证集比较与测试指标；
[metrics.json](../reports/metrics.json)记录环境版本及部署模型 SHA-256。全部 56,746 条测试交易
均已用于核对 JSON 推理与 scikit-learn 的概率及标签一致性。

按[首页训练指南](../README.zh-CN.md#复现训练与图表)重新生成产物。训练会覆盖模型、示例、指标
及评估图。采用新模型后，需要重新生成基础设施模板并更新云端函数，确保部署模型校验值与
报告证据一致。
