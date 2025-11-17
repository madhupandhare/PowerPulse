import boto3
import json
import csv
from io import StringIO
from datetime import datetime

dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
s3 = boto3.client('s3', region_name='us-east-1')
sns = boto3.client('sns', region_name='us-east-1')

TABLE_NAME = 'PowerPulseReadings'
BUCKET_NAME = 'powerpulse-backups-bucket'
SNS_NOTIFICATION_ARN = 'arn:aws:sns:us-east-1:344910968121:PowerPulseAlerts'

def lambda_handler(event, context):
    for record in event['Records']:
        message = json.loads(record['Sns']['Message'])
        user_id = message.get('user_id')

        table = dynamodb.Table(TABLE_NAME)
        response = table.query(
            KeyConditionExpression='user_id = :uid',
            ExpressionAttributeValues={':uid': user_id}
        )
        readings = response.get('Items', [])

        # Generate CSV
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=['timestamp', 'device_id', 'energy_type', 'value'])
        writer.writeheader()
        for r in readings:
            writer.writerow({
                'timestamp': r.get('timestamp'),
                'device_id': r.get('device_id'),
                'energy_type': r.get('energy_type'),
                'value': r.get('value')
            })

        filename = f'report_{user_id}_{datetime.now().strftime("%Y%m%d%H%M%S")}.csv'
        s3.put_object(Bucket=BUCKET_NAME, Key=filename, Body=output.getvalue())

        # Generate pre-signed URL
        presigned_url = s3.generate_presigned_url(
            'get_object',
            Params={'Bucket': BUCKET_NAME, 'Key': filename},
            ExpiresIn=3600
        )

        # Notify user via SNS
        sns.publish(
            TopicArn=SNS_NOTIFICATION_ARN,
            Message=json.dumps({'user_id': user_id, 'report_url': presigned_url}),
            Subject='Your Report is Ready'
        )

    return {'status': 'success'}
