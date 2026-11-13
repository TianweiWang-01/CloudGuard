"""Generate a self-contained CloudFormation template from the current JSON model."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]

def build():
    inference = (ROOT / 'cloudguard/inference.py').read_text()
    inference = inference.replace("DEFAULT_MODEL = Path(__file__).resolve().parents[1] / 'models/model.json'", 'DEFAULT_MODEL = None')
    inference = inference.replace("json.loads(Path(path).read_text())", 'json.loads(MODEL_JSON)')
    handler = (ROOT / 'cloudguard/lambda_handler.py').read_text().replace('from cloudguard.inference import Predictor', '')
    code = 'MODEL_JSON = ' + repr((ROOT / 'models/model.json').read_text()) + '\n' + inference + '\n' + handler
    template = {
        'AWSTemplateFormatVersion': '2010-09-09',
        'Description': 'CloudGuard coursework: Kinesis to Lambda fraud inference to DynamoDB',
        'Resources': {
            'Transactions': {'Type': 'AWS::Kinesis::Stream', 'Properties': {
                'ShardCount': 1, 'RetentionPeriodHours': 24,
                'StreamModeDetails': {'StreamMode': 'PROVISIONED'}}},
            'Results': {'Type': 'AWS::DynamoDB::Table', 'Properties': {
                'BillingMode': 'PAY_PER_REQUEST',
                'AttributeDefinitions': [{'AttributeName': 'transaction_id', 'AttributeType': 'S'}],
                'KeySchema': [{'AttributeName': 'transaction_id', 'KeyType': 'HASH'}]}},
            'Failures': {'Type': 'AWS::SQS::Queue', 'Properties': {'MessageRetentionPeriod': 345600}},
            'Logs': {'Type': 'AWS::Logs::LogGroup', 'Properties': {
                'LogGroupName': {'Fn::Sub': '/aws/lambda/${AWS::StackName}-inference'},
                'RetentionInDays': 7}},
            'ExecutionRole': {'Type': 'AWS::IAM::Role', 'Properties': {
                'AssumeRolePolicyDocument': {'Version': '2012-10-17', 'Statement': [{
                    'Effect': 'Allow', 'Principal': {'Service': 'lambda.amazonaws.com'},
                    'Action': 'sts:AssumeRole'}]},
                'Policies': [{'PolicyName': 'CloudGuardRuntime', 'PolicyDocument': {
                    'Version': '2012-10-17', 'Statement': [
                        {'Effect': 'Allow', 'Action': ['kinesis:DescribeStream', 'kinesis:DescribeStreamSummary',
                            'kinesis:GetRecords', 'kinesis:GetShardIterator', 'kinesis:ListShards'],
                            'Resource': {'Fn::GetAtt': ['Transactions', 'Arn']}},
                        {'Effect': 'Allow', 'Action': 'dynamodb:PutItem',
                            'Resource': {'Fn::GetAtt': ['Results', 'Arn']}},
                        {'Effect': 'Allow', 'Action': 'sqs:SendMessage',
                            'Resource': {'Fn::GetAtt': ['Failures', 'Arn']}},
                        {'Effect': 'Allow', 'Action': ['logs:CreateLogStream', 'logs:PutLogEvents'],
                            'Resource': {'Fn::GetAtt': ['Logs', 'Arn']}},
                    ]}}]}},
            'Inference': {'Type': 'AWS::Lambda::Function', 'Properties': {
                'FunctionName': {'Fn::Sub': '${AWS::StackName}-inference'},
                'Runtime': 'python3.13', 'Handler': 'index.handler',
                'Role': {'Fn::GetAtt': ['ExecutionRole', 'Arn']},
                'MemorySize': 256, 'Timeout': 30,
                'Environment': {'Variables': {'TABLE_NAME': {'Ref': 'Results'}}},
                'Code': {'ZipFile': code}}},
            'StreamMapping': {'Type': 'AWS::Lambda::EventSourceMapping', 'Properties': {
                'EventSourceArn': {'Fn::GetAtt': ['Transactions', 'Arn']},
                'FunctionName': {'Ref': 'Inference'}, 'StartingPosition': 'TRIM_HORIZON',
                'BatchSize': 10, 'MaximumBatchingWindowInSeconds': 1,
                'MaximumRetryAttempts': 3, 'MaximumRecordAgeInSeconds': 3600,
                'BisectBatchOnFunctionError': True,
                'FunctionResponseTypes': ['ReportBatchItemFailures'],
                'DestinationConfig': {'OnFailure': {'Destination': {'Fn::GetAtt': ['Failures', 'Arn']}}}}},
        },
        'Outputs': {
            'StreamName': {'Value': {'Ref': 'Transactions'}},
            'TableName': {'Value': {'Ref': 'Results'}},
            'FunctionName': {'Value': {'Ref': 'Inference'}},
            'FailureQueueUrl': {'Value': {'Ref': 'Failures'}},
            'LogGroupName': {'Value': {'Ref': 'Logs'}},
        },
    }
    compile(code, 'index.py', 'exec')
    target = ROOT / 'infra/cloudformation.json'
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(template, indent=2) + '\n')
    print(target)
    return template

if __name__ == '__main__':
    build()
