import asyncio, json, time
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--proxy-pac-url=http://127.0.0.1:10811/pac?t=639204007483851861",
            ]
        )
        
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        
        page = await context.new_page()
        
        # Try old Reddit (easier to scrape)
        await page.goto("https://old.reddit.com/r/plantclinic/hot/", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(8000)
        
        url = page.url
        print(f"URL: {url}")
        
        # Check if blocked
        if "blocked" in url.lower() or "challenge" in url.lower():
            print("BLOCKED")
        else:
            # Get page text
            text = await page.evaluate("() => document.body.innerText")
            print(f"Text length: {len(text)}")
            print(text[:1000])
            
            # Try to extract posts from old Reddit
            posts = await page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('.thing').forEach(el => {
                    const titleEl = el.querySelector('a.title');
                    const scoreEl = el.querySelector('.score.unvoted');
                    const commentsEl = el.querySelector('a.comments');
                    const timeEl = el.querySelector('time');
                    
                    results.push({
                        title: titleEl?.innerText?.trim() || '',
                        url: titleEl?.href || '',
                        score: scoreEl?.innerText?.trim() || '0',
                        comments: commentsEl?.innerText?.trim() || '0',
                        time: timeEl?.getAttribute('datetime') || '',
                        subreddit: el.getAttribute('data-subreddit') || ''
                    });
                });
                return results;
            }""")
            
            print(f"\nPosts found: {len(posts)}")
            for p in posts[:5]:
                print(f"  - {p['title'][:60]} | Score: {p['score']}")
            
            if posts:
                with open("E:/Geo发布系统/geo-publisher-pro/data/reddit_old.json", "w") as f:
                    json.dump(posts, f, indent=2)
        
        await browser.close()

asyncio.run(main())
