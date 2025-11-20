# deploy_api_integration.py
import boto3
import json
import time

REGION = "us-east-1"
API_NAME = "powerpulse_api_s3"
RESOURCE_ID = "tzutg5plj4"   # given
HTTP_METHOD = "POST"         # method to add
LAMBDA_NAME = "PowerPulseReportLambda"
STAGE_NAME = "prod"

session = boto3.Session(region_name=REGION)
apigw = session.client("apigateway")
lambda_client = session.client("lambda")
sts = session.client("sts")
account_id = sts.get_caller_identity()["Account"]

def find_rest_api_by_name(name):
    apis = apigw.get_rest_apis(limit=500).get("items", [])
    for a in apis:
        if a["name"] == name:
            return a
    return None

def get_lambda_arn(name):
    resp = lambda_client.get_function(FunctionName=name)
    return resp["Configuration"]["FunctionArn"]

def put_method(rest_api_id, resource_id):
    # create method (POST) with no authorization (or set auth as needed)
    try:
        apigw.put_method(
            restApiId=rest_api_id,
            resourceId=resource_id,
            httpMethod=HTTP_METHOD,
            authorizationType='NONE',  # or 'AWS_IAM' or 'CUSTOM'
            apiKeyRequired=False
        )
        print("put_method ok")
    except Exception as e:
        print("put_method error:", e)

def put_integration(rest_api_id, resource_id, lambda_arn):
    uri = f"arn:aws:apigateway:{REGION}:lambda:path/2015-03-31/functions/{lambda_arn}/invocations"
    try:
        apigw.put_integration(
            restApiId=rest_api_id,
            resourceId=resource_id,
            httpMethod=HTTP_METHOD,
            type='AWS_PROXY',
            integrationHttpMethod='POST',
            uri=uri
        )
        print("put_integration ok")
    except Exception as e:
        print("put_integration error:", e)

def add_lambda_permission(rest_api_id, lambda_arn):
    # API Gateway caller principal is apigateway.amazonaws.com
    statement_id = f"apigw-invoke-{rest_api_id}-{RESOURCE_ID}-{HTTP_METHOD}"
    api_invoke_arn = f"arn:aws:execute-api:{REGION}:{account_id}:{rest_api_id}/*/{HTTP_METHOD}/*"
    try:
        lambda_client.add_permission(
            FunctionName=LAMBDA_NAME,
            StatementId=statement_id,
            Action='lambda:InvokeFunction',
            Principal='apigateway.amazonaws.com',
            SourceArn=api_invoke_arn
        )
        print("Added lambda permission for API Gateway")
    except lambda_client.exceptions.ResourceConflictException:
        print("lambda permission already exists (ok)")

def deploy(rest_api_id):
    # create deployment
    resp = apigw.create_deployment(
        restApiId=rest_api_id,
        stageName=STAGE_NAME,
        description=f"Automated deploy at {int(time.time())}"
    )
    print("Deployed:", resp["id"])

def main():
    api = find_rest_api_by_name(API_NAME)
    if not api:
        raise SystemExit(f"REST API named {API_NAME} not found")

    rest_api_id = api["id"]
    print("Found API id:", rest_api_id)

    lambda_arn = get_lambda_arn(LAMBDA_NAME)
    print("Lambda ARN:", lambda_arn)

    put_method(rest_api_id, RESOURCE_ID)
    put_integration(rest_api_id, RESOURCE_ID, lambda_arn)
    add_lambda_permission(rest_api_id, lambda_arn)
    deploy(rest_api_id)
    print("Done. Endpoint:", f"https://{rest_api_id}.execute-api.{REGION}.amazonaws.com/{STAGE_NAME}")

if __name__ == "__main__":
    main()
