# 模型产物

[English](README.md) | 简体中文

`model.json` 是训练后用于部署的模型，包含特征顺序和通过验证集选择的阈值。`cloudguard.inference.Predictor` 仅依靠此文件即可推理，无需外部 Python 依赖。

`example_transaction.json` 是一条匿名化的保留测试交易，用于冒烟测试，其真实标签被有意排除。

`model.joblib` 由训练过程在本地生成，并被 Git 忽略。评估指标、各数据划分的样本数量、数据校验值、环境版本和可移植模型的校验值保存在 `../reports/` 中。
