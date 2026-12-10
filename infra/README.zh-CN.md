# AWS 部署

[English](README.md) | 简体中文 · [项目首页](../README.zh-CN.md)

[CloudFormation 模板](cloudformation.json)创建 Kinesis 数据流、推理 Lambda、按需计费的
DynamoDB 结果表、SQS 失败目的地、日志组、执行角色及事件源映射。模型内嵌到函数，不包含
训练依赖和数据集。Streamlit 看板在本地单独运行。

## 部署状态与默认配置

报告中的云端测量来自 `us-east-2` 中**手工创建的资源**。模板用于支持复现，**尚未在 AWS
部署或验证**，其默认值与实测配置存在差异：

| 配置 | 报告中的实测值 | 模板默认值 |
|---|---|---|
| Python runtime | 3.12 | 3.13 |
| Lambda 内存 | 128 MB | 256 MB |
| Handler | `cloudguard.lambda_handler.handler` | `index.handler` |
| Lambda 超时 | 30 s | 30 s |
| Shard 数／保留时间 | 1／24 h | 1／24 h |
| 事件源 batch size | 10；E2 中还测量了 100 和 500 | 10 |
| Batching window | 0 s | 1 s |
| 最大重试次数 | 2 | 3 |
| 函数错误时二分批次 | 关闭 | 开启 |
| 最大记录年龄 | 已发布证据未记录 | 3,600 s |
| 部分批次失败报告 | 开启 | 开启 |

复现实验需要匹配对应配置，详见[实验说明](../experiments/README.md)。修改模板参数时，应修改
[生成脚本](../scripts/build_infrastructure.py)并重新生成 JSON，避免下一次生成时覆盖改动。

## 前置条件

所有命令从仓库根目录执行。需要 AWS CLI v2、已认证的 profile、所列服务的访问权限，以及
创建模板资源和 IAM 角色的权限。部署前请确认账号的服务可用性与计费安排。

CLI [登录指南](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)介绍浏览器
登录方式。下例统一使用 profile `cloudguard`、区域 `us-east-2`、stack `cloudguard-demo`；
替换为自己的值时，各步骤保持一致。

Smoke 验证还需要 `data/processed/test.csv`，先按[训练说明](../README.zh-CN.md#复现训练与图表)
生成。训练可能覆盖模型与评估产物，部署前请检查这些变化。

## 生成与部署

生成器将当前运行时代码和 JSON 模型内嵌到模板，并在本地编译检查 Python 代码。代码或模型
发生变化后，都需重新生成：

```bash
python3 scripts/build_infrastructure.py
aws login --profile cloudguard --region us-east-2
aws sts get-caller-identity --profile cloudguard --region us-east-2
aws cloudformation validate-template --template-body file://infra/cloudformation.json \
  --profile cloudguard --region us-east-2
aws cloudformation deploy --template-file infra/cloudformation.json \
  --stack-name cloudguard-demo --capabilities CAPABILITY_IAM \
  --profile cloudguard --region us-east-2
aws cloudformation describe-stacks --stack-name cloudguard-demo \
  --query 'Stacks[0].Outputs' --profile cloudguard --region us-east-2
```

输出包含 `StreamName`、`TableName`、`FunctionName`、`FailureQueueUrl` 和 `LogGroupName`。
本地生成和模板校验通过，并不能证明云端部署或事件投递已经成功。

## 验证流水线

部署完成后，发送 20 条精选交易，比较落表预测与本地推理：

```bash
python3 scripts/verify_deployment.py --profile cloudguard --region us-east-2 \
  --stack cloudguard-demo --function cloudguard-demo-inference
```

验证器先等待函数的 Kinesis 映射开启，再检查 20 条交易全部落表，且预测与模型版本一致。
成功后会**覆盖 `reports/cloud_smoke.json`**，记录新部署前请保留已发布证据。样本包含 10 条
欺诈和 10 条正常交易，用于集成验证，不能据此评估自然比例下的检测质量或吞吐能力。

验证器调用 AWS CLI，回放和采集脚本使用 boto3；需确保 SDK 能使用同一已认证 profile。
若浏览器登录仅在 CLI 中可用，请参照登录指南配置 credential-process，不要把凭证复制进仓库。

## 更新已有手工部署

对于 handler 已配置为 `cloudguard.lambda_handler.handler` 的现有函数：

```bash
python3 scripts/package_lambda.py
aws lambda update-function-code --function-name YOUR_FUNCTION \
  --zip-file fileb://dist/cloudguard-lambda.zip --profile cloudguard --region us-east-2
python3 scripts/verify_deployment.py --profile cloudguard --region us-east-2 \
  --stream YOUR_STREAM --table YOUR_TABLE --function YOUR_FUNCTION
```

ZIP 使用包内文件，模板使用内联 `index.py`，两者的 handler 名称不同。手工部署还需预先配置
结果表环境变量、数据流映射、执行角色权限和失败目的地。仅上传代码不会创建这些资源；所需
权限和映射选项可参考模板。

## 费用与清理

预置 Kinesis shard 存在期间可能持续计费，其他资源也可能按使用量产生费用。删除部署前，先
导出结果与日志。删除示例 stack 会移除其数据流、结果表及数据、失败队列、函数、角色和日志：

```bash
aws cloudformation delete-stack --stack-name cloudguard-demo --profile cloudguard --region us-east-2
aws cloudformation wait stack-delete-complete --stack-name cloudguard-demo \
  --profile cloudguard --region us-east-2
```

Stack 删除仅作用于它管理的资源，手工创建的实验资源需单独清理。SQS 目的地保留失败元数据，
不是完整交易归档；数据流保留 24 小时，模板日志保留七天。
