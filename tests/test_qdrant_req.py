# tests/test_qdrant_requests.py

import requests

response = requests.get("http://127.0.0.1:6333/collections")

print(response.status_code)
print(response.text)
