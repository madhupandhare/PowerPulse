"""
AWS Configuration Utility
Provides boto3 clients/resources with automatic credential detection
Works with Cloud9, local development, and production environments
"""

import boto3
import time
import logging
from botocore.exceptions import ClientError, NoCredentialsError, TokenRetrievalError
from django.conf import settings

# ------------------------------------------------------------
# Logging Setup
# ------------------------------------------------------------
logger = logging.getLogger('powerpulse.aws')

# ------------------------------------------------------------
# Cache & Refresh Settings
# ------------------------------------------------------------
_session_cache = {'session': None, 'timestamp': 0, 'ttl': 600}  # 10 min TTL for Cloud9 (temporary creds)
_refresh_attempts = {'count': 0, 'last_attempt': 0}
_MAX_REFRESH_ATTEMPTS = 3
_REFRESH_COOLDOWN = 300  # 5 min cooldown between forced refreshes


# ------------------------------------------------------------
# Session Management
# ------------------------------------------------------------
def get_boto3_session():
    """
    Get boto3 session with automatic credential detection and caching.
    Priority:
    1. Cloud9 instance IAM role (automatic)
    2. AWS CLI credentials (~/.aws/credentials)
    3. Environment variables or Django settings
    """

    current_time = time.time()

    # Check cache validity
    if _session_cache['session'] and (current_time - _session_cache['timestamp']) < _session_cache['ttl']:
        try:
            sts = _session_cache['session'].client('sts')
            sts.get_caller_identity()  # Validate credentials
            return _session_cache['session']
        except (ClientError, NoCredentialsError, TokenRetrievalError) as e:
            # Handle expired or invalid sessions
            if isinstance(e, ClientError):
                code = e.response['Error']['Code']
                if code in ['ExpiredToken', 'UnrecognizedClientException']:
                    logger.warning("Cached AWS session expired or invalid. Refreshing credentials...")
                else:
                    logger.warning(f"Cached session invalid ({code}). Refreshing...")
            else:
                logger.warning(f"Cached session invalid: {e}. Refreshing...")

            _clear_session_cache()

    # Prevent rapid retries
    if (_refresh_attempts['count'] >= _MAX_REFRESH_ATTEMPTS and
            (current_time - _refresh_attempts['last_attempt']) < _REFRESH_COOLDOWN):
        logger.error(f"Too many refresh attempts. Waiting {_REFRESH_COOLDOWN}s cooldown.")
        raise Exception("AWS credential refresh rate limited")

    # Create new session
    return _create_new_session()


def _create_new_session():
    """Create a new boto3 session with automatic detection."""
    current_time = time.time()
    _refresh_attempts['count'] += 1
    _refresh_attempts['last_attempt'] = current_time

    try:
        # Default: rely on Cloud9 IAM role / AWS CLI / environment vars
        session = boto3.Session(region_name=settings.AWS_REGION)
        sts = session.client('sts')
        identity = sts.get_caller_identity()

        creds = session.get_credentials()
        exp_time = getattr(creds, 'expiry_time', None)
        logger.info(f"AWS credentials detected - User: {identity.get('UserId', 'N/A')}, "
                    f"ARN: {identity.get('Arn', 'N/A')[:70]}...")
        if exp_time:
            logger.info(f"Credential Expiration: {exp_time}")

        # Cache and reset refresh tracking
        _session_cache['session'] = session
        _session_cache['timestamp'] = current_time
        _refresh_attempts['count'] = 0
        _refresh_attempts['last_attempt'] = 0

        return session

    except (ClientError, NoCredentialsError, TokenRetrievalError) as e:
        logger.warning(f"Default AWS credentials failed: {e}")

        # Fallback to explicit credentials from Django settings (for local development)
        if hasattr(settings, 'AWS_ACCESS_KEY_ID') and settings.AWS_ACCESS_KEY_ID:
            try:
                logger.info("Attempting explicit credentials from Django settings...")
                session = boto3.Session(
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                    aws_session_token=getattr(settings, 'AWS_SESSION_TOKEN', None),
                    region_name=settings.AWS_REGION
                )
                sts = session.client('sts')
                identity = sts.get_caller_identity()
                logger.info(f"Explicit AWS credentials valid. ARN: {identity.get('Arn', 'N/A')}")

                # Cache and reset
                _session_cache['session'] = session
                _session_cache['timestamp'] = current_time
                _refresh_attempts['count'] = 0
                _refresh_attempts['last_attempt'] = 0
                return session

            except Exception as settings_error:
                logger.error(f"Explicit credentials failed: {settings_error}")

        # If all methods fail
        logger.error(f"All AWS credential sources failed. Original error: {e}")
        raise Exception(f"No valid AWS credentials found: {e}")


def _clear_session_cache():
    """Clear cached AWS session to force refresh."""
    global _session_cache
    _session_cache['session'] = None
    _session_cache['timestamp'] = 0


# ------------------------------------------------------------
# Generic AWS Resource/Client Factory
# ------------------------------------------------------------
def _get_aws_resource(service_name, **kwargs):
    """
    Generic method to get AWS resources with automatic retry on credential errors.
    """
    max_retries = 2
    for attempt in range(max_retries):
        try:
            session = get_boto3_session()
            if service_name == 'dynamodb':
                return session.resource('dynamodb', **kwargs)
            return session.client(service_name, **kwargs)

        except (ClientError, NoCredentialsError, TokenRetrievalError) as e:
            code = getattr(e, 'response', {}).get('Error', {}).get('Code', 'Unknown')
            logger.warning(f"AWS {service_name} access failed (attempt {attempt + 1}/{max_retries}): {e} [{code}]")
            if attempt == max_retries - 1:
                logger.error(f"Failed to get {service_name} after {max_retries} attempts.")
                raise
            _clear_session_cache()
            time.sleep(1)


# ------------------------------------------------------------
# AWS Service Accessors
# ------------------------------------------------------------
def get_dynamodb_resource():
    """Get DynamoDB resource."""
    return _get_aws_resource('dynamodb')


def get_dynamodb_client():
    """Get DynamoDB client."""
    return _get_aws_resource('dynamodb')


def get_s3_client():
    """Get S3 client."""
    return _get_aws_resource('s3')


def get_sns_client():
    """Get SNS client."""
    return _get_aws_resource('sns')


def get_sqs_client():
    """Get SQS client."""
    return _get_aws_resource('sqs')


def get_iot_client():
    """Get IoT Data client."""
    return _get_aws_resource('iot-data')


def get_cognito_client():
    """Get Cognito Identity Provider client."""
    return _get_aws_resource('cognito-idp')


def get_lambda_client():
    """Get Lambda client."""
    return _get_aws_resource('lambda')


# ------------------------------------------------------------
# Utility Helpers
# ------------------------------------------------------------
def refresh_credentials():
    """Force refresh of AWS credentials."""
    logger.info("Manually refreshing AWS credentials...")
    _clear_session_cache()
    _refresh_attempts['count'] = 0
    _refresh_attempts['last_attempt'] = 0
    return get_boto3_session()


def is_aws_available():
    """Check if AWS services are available."""
    try:
        session = get_boto3_session()
        sts = session.client('sts')
        sts.get_caller_identity()
        return True
    except Exception as e:
        logger.error(f"AWS not available: {e}")
        return False


def get_aws_identity():
    """Return AWS identity info."""
    try:
        session = get_boto3_session()
        sts = session.client('sts')
        return sts.get_caller_identity()
    except Exception as e:
        logger.error(f"Could not get AWS identity: {e}")
        return None
        

