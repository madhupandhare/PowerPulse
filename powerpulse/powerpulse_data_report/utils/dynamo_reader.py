import boto3

dynamodb = boto3.resource('dynamodb')
TABLE_NAME = 'PowerPulseReadings'

def fetch_user_readings(user_id):
    table = dynamodb.Table(TABLE_NAME)
    response = table.query(
        KeyConditionExpression=boto3.dynamodb.conditions.Key('user_id').eq(user_id)
    )
    return response.get('Items', [])
