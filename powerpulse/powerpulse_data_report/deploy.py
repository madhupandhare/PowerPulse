# deploy_lambda.py
import zipfile
import os
import boto3

LAMBDA_NAME = "PowerPulseReportLambda"
ROLE_ARN = "arn:aws:iam::344910968121:role/LabRole"  # set properly
RUNTIME = "python3.9"
HANDLER = "lambda_function.lambda_handler"
PKG_NAME = "lambda_package.zip"
SRC_DIR = "powerpulse_data_report/powerpulse_lambda"

session = boto3.Session(region_name="us-east-1")
lambda_client = session.client("lambda")

def make_zip(zip_name):
    with zipfile.ZipFile(zip_name, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(SRC_DIR):
            for f in files:
                path = os.path.join(root, f)
                arc = os.path.relpath(path, SRC_DIR)
                z.write(path, arc)

if __name__ == "__main__":
    make_zip(PKG_NAME)
    with open(PKG_NAME, "rb") as f:
        code = f.read()
    try:
        # Update if exists
        lambda_client.get_function(FunctionName=LAMBDA_NAME)
        print("Updating existing lambda code...")
        lambda_client.update_function_code(FunctionName=LAMBDA_NAME, ZipFile=code)
    except lambda_client.exceptions.ResourceNotFoundException:
        print("Creating new lambda...")
        lambda_client.create_function(
            FunctionName=LAMBDA_NAME,
            Runtime=RUNTIME,
            Role=ROLE_ARN,
            Handler=HANDLER,
            Code={"ZipFile": code},
            Timeout=300,
            MemorySize=512,
            Environment={"Variables": {
                "DDB_TABLE_NAME": "PowerPulseReadings",
                "REPORT_S3_BUCKET": "powerpulse-data-reports",
                "PRESIGN_EXPIRES": "3600"
            }}
        )
    print("Done.")
