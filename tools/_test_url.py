import requests, urllib3
urllib3.disable_warnings()
url = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
print("Testing S3 URL with verify=False...")
r = requests.head(url, timeout=10, verify=False)
print(f"Status: {r.status_code}")
print(f"Headers: {dict(r.headers)}")
print(f"Content-Length: {r.headers.get('Content-Length', 'unknown')}")
