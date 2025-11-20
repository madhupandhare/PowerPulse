import json
import boto3
import datetime
import io
import csv

S3_BUCKET = "powerpulse-backups-bucket"
S3_PREFIX = "reports/"

s3_client = boto3.client("s3")

def lambda_handler(event, context):
    try:
        # Extract payload info
        user_id = event.get("user_id")  # or email
        report_type = event.get("report_type", "csv")

        if not user_id:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing user_id"})
            }

        # --- Fetch readings from DynamoDB ---
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.Table("PowerPulseReadings")  # Make sure primary key is email/user_id

        response = table.query(
            KeyConditionExpression=boto3.dynamodb.conditions.Key('user_id').eq(user_id),
            ScanIndexForward=True
        )
        readings = response.get("Items", [])

        if not readings:
            return {
                "statusCode": 404,
                "body": json.dumps({"error": "No readings found"})
            }

        # --- Generate CSV ---
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Timestamp", "Device", "Energy Type", "Value", "Unit"])
        for r in readings:
            writer.writerow([
                r.get("timestamp", ""),
                r.get("device_id", ""),
                r.get("energy_type", ""),
                r.get("value", ""),
                r.get("unit", "")
            ])

        report_content = output.getvalue().encode("utf-8")

        # --- Upload to S3 ---
        timestamp = datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
        report_filename = f"{user_id}_{timestamp}.csv"
        s3_key = f"{S3_PREFIX}{report_filename}"

        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=report_content,
            ContentType="text/csv"
        )

        # --- Generate presigned URL ---
        presigned_url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": S3_BUCKET, "Key": s3_key},
            ExpiresIn=3600
        )

        return {
            "statusCode": 200,
            "body": json.dumps({"report_url": presigned_url})
        }

    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }
