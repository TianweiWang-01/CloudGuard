# Streamlit 看板

[English](README.md) | 简体中文 · [项目首页](../README.zh-CN.md)

连接已有 CloudGuard DynamoDB 结果表的本地只读监控页面，展示唯一交易数、模型标记、每分钟
处理量和最近处理时间。需要 AWS 读表权限，没有离线数据模式。数据可以来自手工创建的表或
[模板部署](../infra/README.zh-CN.md)。

## 启动看板

从仓库根目录执行，使用对结果表具有只读权限的独立 profile，将 `YOUR_TABLE` 替换为实际表名：

```bash
python3.13 -m venv .venv-dashboard
source .venv-dashboard/bin/activate
python -m pip install -r dashboard/requirements.txt
export AWS_PROFILE=cloudguard-dashboard
export AWS_REGION=us-east-2
export AWS_DEFAULT_REGION=us-east-2
export CLOUDGUARD_TABLE=YOUR_TABLE
streamlit run dashboard/app.py --server.address 127.0.0.1
```

打开 `http://localhost:8501`。表名与区域也可在侧边栏填写；通过 CloudFormation 部署时，使用其
`TableName` 输出。自动刷新间隔为五秒，**Refresh now** 清空扫描缓存。凭证保存在仓库之外。

发送交易时，另开终端，使用主项目依赖环境和具有 Kinesis 写权限的 profile。先按首页训练步骤
生成 `data/processed/test.csv`：

```bash
export AWS_PROFILE=cloudguard
python scripts/replay.py --stream YOUR_STREAM --region us-east-2 \
  --limit 20 --rate 1 --run-id "dashboard-$(date -u +%Y%m%dT%H%M%SZ)"
```

自然比例下的小样本可能没有告警。生成的 `demo_curated.csv` 可用于明确标注的富集演示，需与
正式性能实验分开展示。

## 只读权限

看板身份需要结果表的 `dynamodb:Scan` 权限。将下面的 ARN 替换为实际表 ARN；看板身份与
producer、Lambda 执行角色分别配置：

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Action": "dynamodb:Scan", "Resource": "RESULTS_TABLE_ARN"}
  ]
}
```

## 页面含义

| 展示项 | 含义 |
|---|---|
| Unique transactions | 已加载数据按 `transaction_id` 去重后的数量 |
| Model-flagged／告警 | `prediction=1` 的交易；分数显示九位小数 |
| Model-flagged rate | 已选择且已加载的交易中，被模型标记的比例 |
| Last processed | 最新存储字段 `processed_at` 距当前的时间 |
| Processed per minute | 按 `processed_at` 聚合的每分钟计数，显示 UTC 时间 |
| Runs 筛选 | 使用 `run_id` 筛选已加载数据，旧记录缺失时回退到交易 ID 前缀 |

标记是模型判断，分数未经校准。标记率不能代表真实欺诈率；页面没有真实标签，不能用于计算
Precision 或 Recall。

## 限制

页面分页扫描，最多加载 **25,000 条**，再在本地排序。DynamoDB 扫描顺序未定义，截断后所有
计数与比率仅描述已加载的子集；随后筛选运行不会补读缺失数据。数据量增长后需要设计合适的
索引和查询方式，重复扫描也会消耗表读取容量。

重复投递会覆盖同一交易主键，因此计数不含重复投递，也不是 Lambda 调用次数。`processed_at`
在写入返回前生成；写入完成延迟应参考[实验日志](../experiments/README.md)。
