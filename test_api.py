import requests

url = "https://llm.chiasegpu.vn/v1/messages"
headers = {
    "Authorization": "Bearer sk-92fc28e5891afde8e5763cb984f196a9f8e3f0ac34e400a31c4ea3b62f17471e",
    "anthropic-version": "2023-06-01",
    "Content-Type": "application/json"
}
payload = {
    "model": "claude-haiku-4.5",
    "max_tokens": 10,
    "messages": [{"role": "user", "content": "Hello"}]
}

try:
    r = requests.post(url, headers=headers, json=payload)
    print("MESSAGES Endpoint:", r.status_code, r.text)
except Exception as e:
    print(e)
