# AWS 部署

[English](README.md) | 简体中文

`cloudformation.json` 会创建：包含一个 shard 的预置模式 Kinesis 数据流、内嵌训练后 JSON 模型的 Python Lambda、按需计费的 DynamoDB 表、SQS 失败目的地、保留七天的日志组、按资源限定权限的 Lambda 执行角色，以及事件源映射。

模板由当前模型和运行时代码生成。修改任一内容后，都需要重新生成：

```bash
python3 scripts/build_infrastructure.py
```

## 个人 AWS 账号

使用 Kinesis Data Streams 需要账号具有该服务的访问权限。新 AWS Free 账号计划可能限制该服务，即使促销额度仍有余额；部署前应检查账号计划。升级计费计划必须由账号持有人明确决定。参见 [AWS 各账号计划支持的服务](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html)。

安装 AWS CLI v2，并通过浏览器登录，无需使用长期访问密钥：

```bash
aws login --profile cloudguard --region us-east-1
aws sts get-caller-identity --profile cloudguard --region us-east-1
aws cloudformation validate-template --template-body file://infra/cloudformation.json --profile cloudguard --region us-east-1
aws cloudformation deploy --template-file infra/cloudformation.json --stack-name cloudguard-demo --capabilities CAPABILITY_IAM --profile cloudguard --region us-east-1
aws cloudformation describe-stacks --stack-name cloudguard-demo --query 'Stacks[0].Outputs' --profile cloudguard --region us-east-1
```

使用有权创建上述资源及 IAM 角色的账号。上面的区域仅为示例，实际操作时应始终使用同一部署区域。AWS 浏览器登录和 IAM 前置条件见 [CLI 登录指南](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)。

部署后，可运行 `python3 scripts/verify_deployment.py --profile cloudguard --region us-east-1`，自动进行 20 条交易的功能冒烟测试。脚本发送明确标注为精选的保留测试样本，检查落表分数和标签与本地推理是否一致，并且只在成功后写入 `reports/cloud_smoke.json`。这不是具有代表性的模型评估，也不是吞吐量基准测试。验证使用已认证的 AWS CLI，不需要 SDK 凭证桥接。

手动冒烟测试时，将输出中的 `StreamName` 用于 `scripts/replay.py`。生产者的 SDK 必须使用已认证的 profile。如果已安装的 boto3 版本不支持控制台登录会话，应按 CLI 登录指南配置凭证进程（credential-process）桥接，不要将凭证复制进仓库。确认对应 `transaction_id` 的预测结果出现在输出 DynamoDB 表中。

## 费用与清理

这套部署不保证免费。只要数据流存在，预置 Kinesis shard 就会持续产生费用，即使没有演示流量。其他资源也可能按使用量收费。演示结束、不再需要资源后删除 stack；这会删除数据流、结果表及其内容、失败队列、函数、角色和日志组：

```bash
aws cloudformation delete-stack --stack-name cloudguard-demo --profile cloudguard --region us-east-1
aws cloudformation wait stack-delete-complete --stack-name cloudguard-demo --profile cloudguard --region us-east-1
```

导出需要保留的评估证据之后，再执行清理。

SQS 失败目的地保存失败元数据，并非完整交易归档。数据流保留时间为 24 小时。本模板不包含展示页面。
