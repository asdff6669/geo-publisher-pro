import asyncio, json, time
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--proxy-pac-url=http://127.0.0.1:10811/pac"]
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()
        
        # Test with a known post
        await page.goto("https://www.reddit.com/r/plantclinic/comments/1mklp9w/", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(8000)
        
        url = page.url
        title = await page.title()
        print(f"URL: {url}")
        print(f"Title: {title}")
        
        if "blocked" in url.lower() or "challenge" in url.lower():
            print("BLOCKED")
        elif "login" in url.lower():
            print("LOGIN REQUIRED")
        else:
            text = await page.evaluate("() => document.body.innerText")
            print(f"Text length: {len(text)}")
            print(text[:1500])
            
            # Try to extract comments
            comments = await page.evaluate("""() => {
                const r = [];
                const selectors = ['shreddit-comment', '[slot="comment"]', '.comment', '.md'];
                for (const sel of selectors) {
                    const els = document.querySelectorAll(sel);
                    if (els.length > 0) {
                        els.forEach(el => {
                            r.push({
                                text: (el.innerText || '').trim().substring(0, 500),
                                tag: el.tagName,
                                cls: (el.className || '').substring(0, 100)
                            });
                        });
                        break;
                    }
                }
                return r;
            }""")
            
            print(f"Comments found: {len(comments)}")
            for c in comments[:5]:
                txt = c.get('text', '')
                print(f"  - {txt[:100]}")
        
        await browser.close()

asyncio.run(main())
