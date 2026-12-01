# 外部预训练参考模型

[English](README.md) | 简体中文

这些是基于 ULB 信用卡数据集训练的第三方教学模型。它们的权重通过下载获得，并非由 CloudGuard 训练。它们不会替代 `../model.json`，也不会打包进 Lambda 部署产物。

| 模型产物 | 上游报告的测试 AP / PR-AUC | Precision | Recall | F1 | 上游数据划分 |
|---|---:|---:|---:|---:|---|
| [SMOTE + 随机森林](https://huggingface.co/shalev396/credit-card-fraud) | 0.801642 | 0.9200 | 0.726316 | 0.811765 | 去重后按类别分层，以 60/20/20 划分 |
| [XGBoost](https://huggingface.co/careerbytecode/mlops-ref-finance-fraud) | 0.804963 | 0.8750 | 0.746667 | 0.805755 | 按时间顺序划分，最后 20% 用作测试集 |

**这些数值是上游发布者的报告，并非 CloudGuard 独立复现的结果。** 由于预处理、划分中的具体样本、去重规则和阈值不同，不能直接根据表中数字与本项目基线进行模型排名。这两份产物也不足以证明模型处于行业领先水平或已适用于生产环境。

## 来源与校验

`manifest.json` 固定了各上游仓库的版本，并记录每份随仓库保存的产物的 SHA-256 和字节数。权重哈希已与上游 Hugging Face LFS 对象标识核对。两位发布者均提供 MIT 许可证，原始文件保留在对应目录中。XGBoost 发布者区分了文档许可与软件许可，因此我们链接到其模型卡，而不复制其中的说明文字。

校验现有文件或恢复缺失文件：

```bash
python3 scripts/download_pretrained.py
```

该脚本不会反序列化任何产物。`.joblib` 文件采用基于 pickle 的序列化方式，加载时可能执行代码。本项目尚未加载这些文件或对其进行冒烟测试。加载之前，应审查上游代码，并使用独立、可丢弃的环境。哈希匹配只能确认文件身份，不能证明安全性或预测质量。未经兼容性审查和功能验证，不要将这些产物接入 AWS 推理链路。

## SMOTE + 随机森林

目录：`shalev396_smote_rf/`。

- `model.joblib`：拟合后的随机森林（3,199,200 字节）。
- `scaler.joblib`：必需的、已经拟合的 RobustScaler（807 字节）。
- `config.json`：上游特征结构、特征顺序、阈值和依赖版本。
- `metrics.json`：原始发布者报告的指标。
- `LICENSE`：原始 MIT 许可证声明，版权归 Shalev Ben Moshe 所有。

上游模型要求输入顺序为 `V1` 至 `V28`，之后是经过缩放的 `Amount` 和 `Time`，共 30 个 float32 特征。必须使用随附 scaler 变换 Amount 和 Time，并保持列顺序。不要将本项目的 29 特征 Lambda 请求直接输入该模型。其发布的分类阈值为 0.57。`config.json` 还描述了一个可选的 Keras 模型，但我们没有下载该模型。

记录的环境使用 scikit-learn 1.9.1、numpy 2.5.3、pandas 3.0.6 和 joblib 1.6.0。完整加载说明和训练细节见所固定上游版本的模型卡。

## XGBoost

目录：`careerbytecode_xgboost/`。

- `pipeline.joblib`：上游原始 `model/pipeline.joblib`（491,086 字节）。
- `training_config.json`：上游特征、训练配置和环境版本。
- `metrics.json`：原始发布者报告的指标和阈值。
- `LICENSE`：原始 MIT 许可证声明，版权归 CareerByteCode 所有。

发布者要求输入为包含 29 个数值列的 DataFrame：`V1` 至 `V28`，随后是 `Amount`。`Time` 用于数据划分，不作为推理特征。推荐阈值为 0.7017。记录的环境包含 xgboost 3.2.0、scikit-learn 1.8.0、numpy 2.4.6、pandas 2.3.3 和 joblib 1.5.3；尚未验证这些产物与本项目环境的兼容性。

## 评估边界

这两份产物均使用了 CloudGuard 所用的公开 ULB 数据集中的部分数据进行训练，不能假定它们的训练数据与本项目测试集互不重叠。不要将它们在本项目测试集上的得分报告为独立保留测试集上的对比结果。应将上游发布结果单独列出，或使用本项目自己的数据划分重新训练相应算法，进行受控对比。这些预训练产物本身也无法解决 AWS 账号计划对服务访问的限制。
