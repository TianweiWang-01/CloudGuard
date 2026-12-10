# AWS deployment

English | [简体中文](README.zh-CN.md) · [Project overview](../README.md)

The [CloudFormation template](cloudformation.json) provisions a Kinesis stream, inference Lambda,
on-demand DynamoDB results table, SQS failure destination, log group, execution role, and event
source mapping. The model is embedded in the function; training dependencies and datasets are
excluded. The Streamlit dashboard runs separately on your computer.

## Deployment status and defaults

The report's cloud measurements came from **manually created resources** in `us-east-2`.
This template is provided for reproduction but **has not been deployed or verified in AWS**.
Its defaults differ from the recorded experiment:

| Setting | Recorded experiment | Template default |
|---|---|---|
| Python runtime | 3.12 | 3.13 |
| Lambda memory | 128 MB | 256 MB |
| Handler | `cloudguard.lambda_handler.handler` | `index.handler` |
| Lambda timeout | 30 s | 30 s |
| Shards / retention | 1 / 24 h | 1 / 24 h |
| Mapping batch size | 10; 100 and 500 in E2 | 10 |
| Batching window | 0 s | 1 s |
| Retry attempts | 2 | 3 |
| Bisect on function error | Off | On |
| Maximum record age | Not recorded in published evidence | 3,600 s |
| Partial batch failure reporting | Enabled | Enabled |

Matching the report requires matching its configuration; see
[experiment details](../experiments/README.md). Change template settings in
[the generator](../scripts/build_infrastructure.py) and regenerate the JSON so future builds
preserve your changes.

## Prerequisites

Run all commands from the repository root. You need AWS CLI v2, an authenticated profile, access
to the listed services, and permission to create the template's resources and IAM role. Confirm
service availability and billing arrangements for your account before deployment.

The CLI [sign-in guide](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)
describes browser-based login. The examples use profile `cloudguard`, region `us-east-2`, and
stack `cloudguard-demo`; use your own values consistently.

The smoke test also requires `data/processed/test.csv`. Generate it using the
[training instructions](../README.md#reproduce-training-and-figures) first. Training can overwrite
model and evaluation artifacts; review those changes before deploying.

## Generate and deploy

The generator embeds the current runtime source and JSON model, and compiles the embedded Python
locally. Regenerate after changing either source or model:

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

Outputs include `StreamName`, `TableName`, `FunctionName`, `FailureQueueUrl`, and `LogGroupName`.
Local generation and template validation do not establish that deployment or event delivery works.

## Verify the pipeline

Once deployment is complete, send a curated 20-transaction batch and compare persisted predictions
with local inference:

```bash
python3 scripts/verify_deployment.py --profile cloudguard --region us-east-2 \
  --stack cloudguard-demo --function cloudguard-demo-inference
```

The verifier waits for the function's Kinesis mapping to be enabled, then checks that all 20
transactions persist with matching predictions and model version. On success it **overwrites
`reports/cloud_smoke.json`**. Preserve the published evidence before recording a new deployment.
The batch contains 10 frauds and 10 legitimate transactions, so it verifies integration rather
than representative detection quality or throughput.

The verifier invokes the AWS CLI. Replay and collection use boto3; ensure the same authenticated
profile is available to the SDK. If browser login works only in the CLI, consult the sign-in
guide's credential-process configuration rather than copying credentials into this repository.

## Update an existing manual deployment

For an existing function configured with handler `cloudguard.lambda_handler.handler`:

```bash
python3 scripts/package_lambda.py
aws lambda update-function-code --function-name YOUR_FUNCTION \
  --zip-file fileb://dist/cloudguard-lambda.zip --profile cloudguard --region us-east-2
python3 scripts/verify_deployment.py --profile cloudguard --region us-east-2 \
  --stream YOUR_STREAM --table YOUR_TABLE --function YOUR_FUNCTION
```

The ZIP uses package files; the template uses inline `index.py`. Their handler names differ.
The manual deployment must already have the results table environment variable, stream mapping,
execution-role permissions, and failure destination configured. Code upload alone does not create
those resources. The template shows the required permissions and mapping options.

## Costs and cleanup

A provisioned Kinesis shard can incur ongoing charges while it exists; the other resources can
also incur usage charges. Export results and logs before removing a deployment. Deleting the
example stack removes its stream, results table and data, failure queue, function, role, and logs:

```bash
aws cloudformation delete-stack --stack-name cloudguard-demo --profile cloudguard --region us-east-2
aws cloudformation wait stack-delete-complete --stack-name cloudguard-demo \
  --profile cloudguard --region us-east-2
```

Stack deletion applies to resources managed by that stack. The manually created experiment
resources require separate cleanup. The SQS destination retains failure metadata rather than a
full transaction archive; stream retention is 24 hours and template log retention is seven days.
