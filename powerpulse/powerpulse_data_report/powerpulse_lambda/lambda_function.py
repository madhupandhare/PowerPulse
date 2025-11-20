# lambda_function.py
import os
import json
import csv
from io import StringIO
from datetime import datetime
import boto3
from boto3.dynamodb.conditions import Key

# Environment variables (configure in Lambda)
TABLE_NAME = os.environ.get("DDB_TABLE_NAME", "PowerPulseReadings")
BUCKET = os.environ.get("S3_BUCKET_NAME", "powerpulse-backups-bucket")
PRESIGN_EXPIRES = int(os.environ.get("PRESIGN_EXPIRES", "3600"))

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")


def query_readings_for_user(user_id):
    """Query DynamoDB by user_id"""
    table = dynamodb.Table(TABLE_NAME)
    try:
        response = table.query(
            KeyConditionExpression=Key("user_id").eq(user_id)
        )
        return response.get("Items", [])
    except Exception as e:
        raise RuntimeError(f"DynamoDB query failed: {e}")


def generate_csv_string(rows):
    """Generate CSV string from DynamoDB items"""
    buf = StringIO()
    fieldnames = ["timestamp", "device_id", "energy_type", "value"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for r in rows:
        writer.writerow({
            "timestamp": r.get("timestamp", ""),
            "device_id": r.get("device_id", ""),
            "energy_type": r.get("energy_type", ""),
            "value": r.get("value", "")
        })
    return buf.getvalue()


def upload_to_s3(user_id, content, ext="csv"):
    """Upload content to S3 and return presigned URL"""
    now = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    key = f"reports/{user_id}/report_{now}.{ext}"
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=content.encode("utf-8"),
        ContentType="text/csv"
    )
    url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET, "Key": key},
        ExpiresIn=PRESIGN_EXPIRES
    )
    return key, url


def lambda_handler(event, context):
    """
    Lambda entrypoint for API Gateway.
    Expects JSON body with 'user_id' and optional 'report_type'.
    Returns JSON: {"report_url": "...", "s3_key": "..."}
    """
    # 1) Parse payload
    body = event.get("body")
    if isinstance(body, str):
        try:
            payload = json.loads(body)
        except Exception:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Invalid JSON body"})
            }
    else:
        payload = event.get("queryStringParameters") or event or {}

    user_id = payload.get("user_id")
    report_type = payload.get("report_type", "csv")

    if not user_id:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "user_id is required"})
        }

    # 2) Query DynamoDB
    try:
        rows = query_readings_for_user(user_id)
        if not rows:
            return {
                "statusCode": 404,
                "body": json.dumps({"error": "No readings found for this user"})
            }
    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }

    # 3) Generate CSV
    try:
        content = generate_csv_string(rows)
        ext = "csv"
    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": f"Failed to generate report: {str(e)}"})
        }

    # 4) Upload to S3
    try:
        s3_key, presigned_url = upload_to_s3(user_id, content, ext=ext)
    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": f"Failed to upload to S3: {str(e)}"})
        }

    # 5) Success
    return {
        "statusCode": 200,
        "body": json.dumps({"report_url": presigned_url, "s3_key": s3_key})
    }
