#!/usr/bin/env python3
"""CDK application entry point."""

import aws_cdk as cdk
from stacks.travel_agent_stack import TravelAgentStack

app = cdk.App()

TravelAgentStack(
    app,
    "TravelReimbursementAgentStack",
    description="AI-powered travel reimbursement approval agent",
    env=cdk.Environment(
        account=app.node.try_get_context("account"),
        region=app.node.try_get_context("region") or "us-east-1",
    ),
)

app.synth()
