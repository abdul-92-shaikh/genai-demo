FROM public.ecr.aws/lambda/python:3.12

WORKDIR /var/task

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY src/ ./src/
COPY data/ ./data/

# Lambda handler entry point
CMD ["src.api.lambda_handler.handler"]
