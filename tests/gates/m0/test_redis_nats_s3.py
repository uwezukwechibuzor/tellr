"""
Gate M0: Write/read round-trips on Redis, NATS, and MinIO (S3).
"""
import asyncio
import uuid

import boto3
import nats
import pytest
import redis

from .conftest import NATS_URL, REDIS_URL, S3_ACCESS_KEY, S3_BUCKET, S3_ENDPOINT, S3_SECRET_KEY


def test_redis_roundtrip() -> None:
    r = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=5, decode_responses=True)
    key = f"gate:m0:test:{uuid.uuid4().hex}"
    value = "gate-m0-redis-ok"
    try:
        r.set(key, value, ex=60)
        got = r.get(key)
        assert got == value, f"Redis roundtrip failed: set {value!r}, got {got!r}"
    finally:
        r.delete(key)
        r.close()


def test_nats_pubsub() -> None:
    subject = f"gate.m0.test.{uuid.uuid4().hex}"
    received: list[bytes] = []

    async def _run() -> None:
        nc = await nats.connect(NATS_URL)
        try:
            sub = await nc.subscribe(subject)
            await nc.publish(subject, b"gate-m0-nats-ok")
            await nc.flush()
            msg = await asyncio.wait_for(sub.next_msg(), timeout=5.0)
            received.append(msg.data)
            await sub.unsubscribe()
        finally:
            await nc.close()

    asyncio.run(_run())
    assert received == [b"gate-m0-nats-ok"], f"NATS roundtrip failed: {received}"


def test_s3_roundtrip() -> None:
    # LocalStack S3 is exposed on port 9000 but internally uses 4566.
    # boto3 endpoint_url handles this transparently.
    s3 = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
        region_name="us-east-1",
    )
    key = f"gate/m0/test-{uuid.uuid4().hex}.txt"
    body = b"gate-m0-minio-ok"
    try:
        s3.put_object(Bucket=S3_BUCKET, Key=key, Body=body)
        response = s3.get_object(Bucket=S3_BUCKET, Key=key)
        got = response["Body"].read()
        assert got == body, f"MinIO roundtrip failed: put {body!r}, got {got!r}"
    finally:
        try:
            s3.delete_object(Bucket=S3_BUCKET, Key=key)
        except Exception:
            pass
