#!/bin/bash
# LocalStack S3 initialization — create default buckets on startup.
set -e

echo "Creating S3 buckets..."
awslocal s3 mb s3://${S3_BUCKET:-tellr-audio}       --region ${S3_REGION:-us-east-1} 2>/dev/null || true
awslocal s3 mb s3://${S3_BUCKET_TRANSCRIPTS:-tellr-transcripts} --region ${S3_REGION:-us-east-1} 2>/dev/null || true
echo "S3 buckets ready."
