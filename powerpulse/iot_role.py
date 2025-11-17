import boto3
import json

iam_client = boto3.client('iam')

trust_policy = {
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "iot.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}

response = iam_client.create_role(
    RoleName='PowerPulseIoTRole',
    AssumeRolePolicyDocument=json.dumps(trust_policy)
)

print(response)

# Attach policy
policy_arn = 'arn:aws:iam::aws:policy/AmazonIOTFullAccess'
attach_response = iam_client.attach_role_policy(
    RoleName='PowerPulseIoTRole',
    PolicyArn=policy_arn
)

print(attach_response)
aws iam create-role --role-name PowerPulseIoTRole --assume-role-policy-document file://iot-trust-policy.json

