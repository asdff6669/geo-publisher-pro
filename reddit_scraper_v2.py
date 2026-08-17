import json, time, sys
sys.path.insert(0, "E:/Geo发布系统/geo-publisher-pro")

# Reddit Scraper using Playwright (connects to existing Chrome)
from playwright.sync_api import sync_playwright

COOKIES_FILE = "E:/Geo发布系统/geo-publisher-pro/data/cookies/baijiahao.json"

REDDIT_SEARCH_QUERIES = [
    "plant rescue", "save my plant", "my plant is dying", "plant dying",
    "yellow leaves", "brown leaves", "wilting", "root rot", "leaf spot",
    "overwatering", "why is my plant dying", "how do i save my plant",
    "PictureThis", "PictureThis review", "PictureThis premium", "cancel PictureThis",
    "PlantIn", "PlantIn review", "PlantIn premium",
    "PlantNet", "PlantNet review", "PlantSnap", "LeafSnap", "Seek app",
    "plant identification", "identify plant", "what plant is this",
    "plant disease", "plant emergency", "spider mites", "mealybugs", "aphids"
]

SUBREDDITS = [
    "plantclinic", "houseplants", "plants", "gardening",
    "IndoorGarden", "PlantIdentification", "whatsthisplant",
    "plantID", "pinkplants", "monstera", "succulents", "orchids"
]

all_posts = []

print("=== Reddit Plant Market Intelligence Scraper ===")
print()

with sync_playwright() as p:
    # Connect to existing Chrome
    browser = p.chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0] if browser.contexts else browser.new_context()
    
    page = context.new_page()
    
    # Scrape subreddits
    for subreddit in SUBREDDITS[:5]:  # Start with first 5
        url = f"https://www.reddit.com/r/{subreddit}/hot/"
        print(f"\n[Subreddit] r/{subreddit}")
        
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)
            
            # Scroll to load more
            for _ in range(3):
                page.evaluate("window.scrollBy(0, 1000)")
                time.sleep(1)
            
            # Extract posts
            posts = page.evaluate("""() => {
                const results = [];
                const elements = document.querySelectorAll('shreddit-post');
                elements.forEach(el => {
                    results.push({
                        title: el.querySelector('a[slot="title"]')?.innerText || '',
                        score: el.querySelector('faceplate-number')?.innerText || '0',
                        comments: el.querySelector('a[slot="comments"]')?.innerText || '',
                        time: el.querySelector('time')?.getAttribute('datetime') || '',
                        url: el.querySelector('a[slot="title"]')?.href || '',
                        subreddit: el.getAttribute('subreddit-prefixed-name') || '',
                        flair: el.querySelector('span[slot="flair"]')?.innerText || ''
                    });
                });
                return results;
            }""")
            
            print(f"  Found {len(posts)} posts")
            all_posts.extend(posts)
            
        except Exception as e:
            print(f"  Error: {e}")
        
        time.sleep(2)
    
    # Scrape search queries
    for query in REDDIT_SEARCH_QUERIES[:10]:  # Start with first 10
        url = f"https://www.reddit.com/search/?q={query.replace(' ', '+')}&type=posts&sort=new"
        print(f"\n[Search] {query}")
        
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)
            
            for _ in range(2):
                page.evaluate("window.scrollBy(0, 1000)")
                time.sleep(1)
            
            posts = page.evaluate("""() => {
                const results = [];
                const elements = document.querySelectorAll('shreddit-post');
                elements.forEach(el => {
                    results.push({
                        title: el.querySelector('a[slot="title"]')?.innerText || '',
                        score: el.querySelector('faceplate-number')?.innerText || '0',
                        comments: el.querySelector('a[slot="comments"]')?.innerText || '',
                        time: el.querySelector('time')?.getAttribute('datetime') || '',
                        url: el.querySelector('a[slot="title"]')?.href || '',
                        subreddit: el.getAttribute('subreddit-prefixed-name') || '',
                        flair: el.querySelector('span[slot="flair"]')?.innerText || ''
                    });
                });
                return results;
            }""")
            
            print(f"  Found {len(posts)} posts")
            all_posts.extend(posts)
            
        except Exception as e:
            print(f"  Error: {e}")
        
        time.sleep(2)
    
    page.close()

# Save results
output_file = "E:/Geo发布系统/geo-publisher-pro/data/reddit_plant_data.json"
with open(output_file, "w", encoding="utf-8") as f:
    json.dump(all_posts, f, ensure_ascii=False, indent=2)

print(f"\n=== Done ===")
print(f"Total posts collected: {len(all_posts)}")
print(f"Saved to: {output_file}")
