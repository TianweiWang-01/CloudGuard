# AWS deployment

`cloudformation.json` creates a one-shard provisioned Kinesis stream, Python Lambda with the embedded trained JSON model, on-demand DynamoDB table, SQS failure destination, seven-day log group, scoped Lambda execution role, and event source mapping.

The template is generated from the current model and runtime source. Regenerate it after changing either:

```bash
python3 scripts/build_infrastructure.py
```

## Personal AWS account

Install AWS CLI v2 and sign in using the browser. No long-lived access keys are required:

```bash
aws login --profile cloudguard --region us-east-1
aws sts get-caller-identity --profile cloudguard --region us-east-1
aws cloudformation validate-template --template-body file://infra/cloudformation.json --profile cloudguard --region us-east-1
aws cloudformation deploy --template-file infra/cloudformation.json --stack-name cloudguard-demo --capabilities CAPABILITY_IAM --profile cloudguard --region us-east-1
aws cloudformation describe-stacks --stack-name cloudguard-demo --query 'Stacks[0].Outputs' --profile cloudguard --region us-east-1
```

Use an account authorized to create these resources and an IAM role. The region above is an example; use the deployment region consistently. AWS browser sign-in and IAM prerequisites are documented in the [CLI login guide](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html).

For a first smoke test, use the output `StreamName` with `scripts/replay.py`. The producer's SDK must use the authenticated profile. If the installed boto3 version does not support console-login sessions, configure the credential-process bridge documented in the CLI login guide rather than copying credentials into the repository. Verify that the corresponding `transaction_id` reaches the output DynamoDB table.

## Costs and cleanup

This is not a free deployment guarantee. The provisioned Kinesis shard incurs ongoing charges while the stream exists, even without demo traffic. Other resources can also incur usage charges. Delete the stack when the demo is no longer needed; this deletes the stream, result table and its contents, failure queue, function, role, and log group:

```bash
aws cloudformation delete-stack --stack-name cloudguard-demo --profile cloudguard --region us-east-1
aws cloudformation wait stack-delete-complete --stack-name cloudguard-demo --profile cloudguard --region us-east-1
```

Do not run cleanup until you have exported any evaluation evidence you want to keep.

The SQS failure destination stores failure metadata; it is not a full transaction archive. Stream retention is 24 hours. The dashboard is not included in this template.
