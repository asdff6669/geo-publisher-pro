import asyncio, json, time
from playwright.async_api import async_playwright

# Reddit scraper using Playwright with system proxy
async def main():
    async with async_playwright() as p:
        # Launch Chrome with system proxy
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--proxy-pac-url=http://127.0.0.1:10811/pac?t=639204007483851861",
                "--disable-blink-features=AutomationControlled"
            ]
        )
        
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        
        page = await context.new_page()
        
        # Test Reddit access
        await page.goto("https://www.reddit.com/r/plantclinic/hot/", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(5000)
        
        url = page.url
        title = await page.title()
        print(f"URL: {url}")
        print(f"Title: {title}")
        
        if "login" in url.lower() or "blocked" in title.lower():
            print("BLOCKED or LOGIN REQUIRED")
        else:
            print("SUCCESS - Can access Reddit!")
            
            # Extract posts
            posts = await page.evaluate("""() => {
                const results = [];
                document.querySelectorAll('shreddit-post').forEach(el => {
                    results.push({
                        title: el.querySelector('a[slot="title"]')?.innerText?.trim() || '',
                        url: el.querySelector('a[slot="title"]')?.href || '',
                        score: el.querySelector('faceplate-number')?.innerText?.trim() || '0',
                        comments: el.querySelector('a[slot="comments"]')?.innerText?.trim() || '0',
                        time: el.querySelector('time')?.getAttribute('datetime') || ''
                    });
                });
                return results;
            }""")
            
            print(f"Posts found: {len(posts)}")
            for p in posts[:5]:
                print(f"  - {p['title'][:60]}")
            
            # Save
            with open("E:/Geo发布系统/geo-publisher-pro/data/reddit_playwright.json", "w") as f:
                json.dump(posts, f, indent=2)
        
        await browser.close()

asyncio.run(main())
