import json
from collections import Counter

# Load all data
with open("E:/Geo发布系统/geo-publisher-pro/data/reddit_posts_v2.json", "r", encoding="utf-8") as f:
    posts = json.load(f)

print(f"Total posts: {len(posts)}")

# Count by source
sources = Counter(p.get("source", "unknown") for p in posts)
for s, c in sources.most_common():
    print(f"  {s}: {c}")

# Count unique subreddits
subreddits = Counter(p.get("subreddit", "") for p in posts if p.get("subreddit"))
print(f"\nUnique subreddits: {len(subreddits)}")
for s, c in subreddits.most_common():
    print(f"  {s}: {c}")

# Sample titles
print("\nSample titles:")
for p in posts[:10]:
    print(f"  - {p.get('title', '')[:70]}")
