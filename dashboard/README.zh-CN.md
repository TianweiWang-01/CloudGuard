# 演示页面

只读 Streamlit 页面，展示 CloudGuard 结果表：最近交易、`prediction=1` 告警、每分钟处理量和模型标记率。
本地运行，不写入任何数据。

需要已部署的 stack（见 [../infra/README.zh-CN.md](../infra/README.zh-CN.md)），没有离线模式。

## 运行

```bash
python3 -m venv .venv-dashboard
source .venv-dashboard/bin/activate
pip install -r dashboard/requirements.txt
export AWS_PROFILE=cloudguard-dashboard AWS_REGION=us-east-1
export CLOUDGUARD_TABLE=$(aws cloudformation describe-stacks --stack-name cloudguard-demo \
  --query "Stacks[0].Outputs[?OutputKey=='TableName'].OutputValue" --output text \
  --profile cloudguard --region us-east-1)
streamlit run dashboard/app.py
```

打开 `http://localhost:8501`，在另一个终端发送交易：

```bash
python scripts/replay.py --stream YOUR_STREAM --region us-east-1 --limit 20 --rate 1
```

只在本机访问，不要公网暴露，不要提交 `.streamlit/secrets.toml`。

## 权限

使用独立的只读身份，不要把读权限加到 Lambda 执行角色上。

```json
{"Version": "2012-10-17", "Statement": [
  {"Effect": "Allow", "Action": "dynamodb:Scan", "Resource": "RESULTS_TABLE_ARN"}]}
```

## 限制

- 表只有分区键，页面分页扫描后在应用侧排序；扫描顺序未定义，最多读取 5,000 条。数据量增长后需要设计时间索引。
- 计数按 `transaction_id` 去重，不含重试投递，也不是 Lambda 调用次数。
- **模型标记率不是真实欺诈率。** 精选演示数据是人为富集的；演示时按运行分别筛选，并明确标注"精选演示"。
- 当前 handler 不写 `run_id`。在补齐之前，页面按 `transaction_id` 前缀分组，这只是展示用的启发式，不是真正的运行标识。
- `processed_at` 在 DynamoDB 写入返回前生成，因此刷新时间差不能当作端到端延迟测量结果。
