"""
AWS CDK v2 stack for the Travel Reimbursement Approval Agent.

Resources:
  - S3 bucket  — policy documents
  - DynamoDB   — claims store (duplicate detection + audit)
  - Lambda     — FastAPI app via Mangum
  - API Gateway — REST API with Lambda proxy integration

Deploy:
    cd deployment/cdk
    pip install -r requirements.txt
    cdk bootstrap  # first time only
    cdk deploy
"""

from __future__ import annotations

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    Stack,
    aws_apigateway as apigw,
    aws_dynamodb as dynamodb,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
)
from constructs import Construct

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


class TravelAgentStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ── S3 — policy documents ─────────────────────────────────────────
        policy_bucket = s3.Bucket(
            self,
            "PolicyBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        # Upload the mock policy document on deploy
        s3deploy.BucketDeployment(
            self,
            "PolicyUpload",
            sources=[s3deploy.Source.asset(str(PROJECT_ROOT / "data" / "policy"))],
            destination_bucket=policy_bucket,
        )

        # ── DynamoDB — claims store ────────────────────────────────────────
        claims_table = dynamodb.Table(
            self,
            "ClaimsTable",
            partition_key=dynamodb.Attribute(
                name="employee_id",
                type=dynamodb.AttributeType.STRING,
            ),
            sort_key=dynamodb.Attribute(
                name="claim_id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # ── Lambda — agent + FastAPI ───────────────────────────────────────
        agent_fn = lambda_.Function(
            self,
            "AgentFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="src.api.lambda_handler.handler",
            code=lambda_.Code.from_asset(
                str(PROJECT_ROOT),
                exclude=[
                    ".git", ".env", "__pycache__", "*.pyc",
                    "deployment/cdk", "tests", ".venv", "node_modules",
                ],
            ),
            memory_size=512,
            timeout=Duration.seconds(120),
            environment={
                "USE_BEDROCK": "true",
                "BEDROCK_MODEL_ID": "anthropic.claude-3-5-sonnet-20241022-v2:0",
                "AWS_REGION_NAME": self.region,
                "USE_LOCAL_DATA": "false",
                "DYNAMODB_TABLE_NAME": claims_table.table_name,
                "S3_POLICY_BUCKET": policy_bucket.bucket_name,
            },
        )

        # Allow Lambda to invoke Claude via Bedrock
        agent_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                resources=["*"],
            )
        )

        # Grant S3 read access for policy docs
        policy_bucket.grant_read(agent_fn)

        # Grant DynamoDB read/write for claims store
        claims_table.grant_read_write_data(agent_fn)

        # ── API Gateway ────────────────────────────────────────────────────
        api = apigw.LambdaRestApi(
            self,
            "TravelReimbursementApi",
            handler=agent_fn,
            description="Travel Reimbursement Approval Agent REST API",
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=apigw.Cors.ALL_METHODS,
            ),
            deploy_options=apigw.StageOptions(
                stage_name="prod",
                throttling_rate_limit=10,
                throttling_burst_limit=20,
            ),
        )

        # ── Outputs ────────────────────────────────────────────────────────
        cdk.CfnOutput(
            self,
            "ApiUrl",
            value=api.url,
            description="API Gateway URL — set this as API_BASE_URL in your .env",
        )
        cdk.CfnOutput(
            self,
            "PolicyBucketName",
            value=policy_bucket.bucket_name,
        )
        cdk.CfnOutput(
            self,
            "ClaimsTableName",
            value=claims_table.table_name,
        )
