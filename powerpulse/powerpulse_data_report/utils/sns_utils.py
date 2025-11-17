import boto3
import json

sns_client = boto3.client('sns', region_name='us-east-1')
SNS_TOPIC_ARN = 'arn:aws:sns:us-east-1:344910968121:PowerPulseAlerts'

def trigger_report_sns(user_id: str):
    """Publish SNS message to trigger report Lambda"""
    sns_client.publish(
        TopicArn=SNS_TOPIC_ARN,
        Message=json.dumps({'user_id': user_id}),
        Subject='GenerateReport'
    )
