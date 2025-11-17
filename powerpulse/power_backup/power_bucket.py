import os
import sys
import boto3
from botocore.exceptions import ClientError


sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'powerpulse.settings')

import django
django.setup()
from django.conf import settings


def create_bucket():
    #creating the bucket for storing the image of reading like meter for future reference

    region = getattr(settings, "AWS_REGION", "us-east-1")
    bucket_name = getattr(settings, "AWS_S3_BUCKET_NAME", "powerpulse-backups-bucket")

    print(f"Creating S3 bucket: {bucket_name} in {region}")

    s3_client = boto3.client('s3', region_name=region)

    try:
        if region == "us-east-1":
            
            s3_client.create_bucket(Bucket=bucket_name)
        else:
            s3_client.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={'LocationConstraint': region}
            )

        print(f"✅ Bucket '{bucket_name}' created successfully in {region}!")

        
        s3_client.put_bucket_versioning(
            Bucket=bucket_name,
            VersioningConfiguration={'Status': 'Enabled'}
        )
        print("✅ Versioning enabled.")

        return {"status": "success", "bucket": bucket_name}

    except ClientError as e:
        if e.response['Error']['Code'] == 'BucketAlreadyOwnedByYou':
            print(f"ℹ️ Bucket '{bucket_name}' already exists and is owned by you.")
        else:
            print("❌ Error creating bucket:", e)
        return {"status": "error", "message": str(e)}


if __name__ == "__main__":
    result = create_bucket()
    print(result)
