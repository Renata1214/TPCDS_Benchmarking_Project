FROM python:3.11-slim-bookworm

COPY requirements.txt /tmp/tpcdi-requirements.txt
RUN pip install --no-cache-dir -r /tmp/tpcdi-requirements.txt
WORKDIR /workspace/tpcdi
CMD ["python", "scripts/check_environment.py", "--etl-only"]
