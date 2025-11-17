import boto3
import zipfile
import os
import shutil

LAMBDA_NAME = 'PowerPulseReportLambda'
ROLE_ARN = 'arn:aws:iam::344910968121:role/LabRole'
RUNTIME = 'python3.9'
HANDLER = 'lambda_function.lambda_handler'

def zip_lambda():
    zipf = 'lambda_package.zip'
    with zipfile.ZipFile(zipf, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for root, dirs, files in os.walk('.'):
            for file in files:
                if file.endswith('.py') or file.endswith('.txt'):
                    zip_file.write(os.path.join(root, file),
                                   os.path.relpath(os.path.join(root, file), '.'))
    return zipf

def deploy_lambda():
    client = boto3.client('lambda')
    zip_file = zip_lambda()
    with open(zip_file, 'rb') as f:
        code_bytes = f.read()

    try:
        response = client.get_function(FunctionName=LAMBDA_NAME)
        # Update existing function
        client.update_function_code(
            FunctionName=LAMBDA_NAME,
            ZipFile=code_bytes,
        )
        print("Lambda updated successfully")
    except client.exceptions.ResourceNotFoundException:
        # Create function if not exists
        client.create_function(
            FunctionName=LAMBDA_NAME,
            Runtime=RUNTIME,
            Role=ROLE_ARN,
            Handler=HANDLER,
            Code={'ZipFile': code_bytes},
            Timeout=300,
            MemorySize=512,
        )
        print("Lambda created successfully")

if __name__ == "__main__":
    deploy_lambda()
