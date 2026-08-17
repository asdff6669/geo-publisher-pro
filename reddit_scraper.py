import requests
import json
import time

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json"
}

def fetch_reddit_json(url, params=None):
    try:
        r = requests.get(url, headers=headers, params=params, timeout=30)
        if r.status_code == 200:
            return r.json()
        else:
            print(f"Error {r.status_code}: {url}")
            return None
    except Exception as e:
        print(f"Exception: {e}")
        return None

# Test: Get r/plantclinic hot posts
print("=== Fetching r/plantclinic ===")
data = fetch_reddit_json("https://www.reddit.com/r/plantclinic/hot.json", {"limit": 25})
if data:
    posts = data.get("data", {}).get("children", [])
    print(f"Got {len(posts)} posts")
    for p in posts[:5]:
        post = p.get("data", {})
        print(f"\nTitle: {post.get('title', '')[:80]}")
        print(f"Score: {post.get('score', 0)} | Comments: {post.get('num_comments', 0)}")
        print(f"Subreddit: {post.get('subreddit', '')}")
else:
    print("Failed to fetch")
