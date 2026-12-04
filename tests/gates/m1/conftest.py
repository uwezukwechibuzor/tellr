"""M1 gate fixtures — inherits M0 service endpoints."""
import os

# API service endpoint
API_URL = os.getenv("API_URL", "http://localhost:8080")
