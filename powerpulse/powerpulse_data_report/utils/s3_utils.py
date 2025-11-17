# utils/s3_utils.py
import boto3
import os
from botocore.exceptions import ClientError

s3 = boto3.client('s3')
PRESIGN_EXPIRATION = int(os.environ.get('PRESIGN_EXPIRATION_SEC', '3600'))  # 1 hour

def upload_to_s3(bucket, key, file_path):
    s3.upload_file(file_path, bucket, key)
    # Return presigned URL
    try:
        url = s3.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': key},
            ExpiresIn=PRESIGN_EXPIRATION
        )
    except ClientError:
        # fallback to https url (if presign fails)
        url = f"https://{bucket}.s3.amazonaws.com/{key}"
    return url
