"""
AWS Lambda entry point — wraps the FastAPI app with Mangum.
The same FastAPI app runs locally via uvicorn and in Lambda via this handler.
"""

from mangum import Mangum
from .main import app

handler = Mangum(app, lifespan="off")
