import boto3
import json

lambda_client = boto3.client('lambda', region_name='us-east-1')

payload = {
    'Records': [
        {'Sns': {'Message': json.dumps({'user_id': 'user123'})}}
    ]
}

response = lambda_client.invoke(
    FunctionName='PowerPulseReportLambda',
    InvocationType='Event',  # 'Event' = async, 'RequestResponse' = sync
    Payload=json.dumps(payload)
)

print(response)
