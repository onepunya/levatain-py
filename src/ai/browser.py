import asyncio

from src.ai import firecrawl, web
from src.ai.tools import tool
from src.config import config_ref

_lock = asyncio.Lock()


async def _guard(route):
    url = route.request.url
    if url.startswith(("data:", "blob:")):
        return await route.continue_()
    try:
        await web.assert_public_url(url)
    except ValueError:
        return await route.abort()
    return await route.continue_()


async def _visit(url: str, job):
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        raise RuntimeError("Playwright belum terpasang: pip install playwright && playwright install chromium")
    url = await web.assert_public_url(url)
    async with _lock, async_playwright() as driver:
        path = config_ref().chromium_path or None
        browser = await driver.chromium.launch(executable_path=path, args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            page = await browser.new_page(service_workers="block")
            await page.route("**/*", _guard)
            await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            await page.wait_for_timeout(2000)
            return await job(page)
        finally:
            await browser.close()


def parse_args(args: str) -> dict:
    lines = [line.strip() for line in args.split("\n") if line.strip()]
    if not lines:
        raise ValueError("Baris pertama harus URL.")
    options = {"url": lines[0], "steps": [], "offset": 0, "links": False, "media": False, "full": False}
    for line in lines[1:13]:
        command, _, value = line.partition(" ")
        command, value = command.lower(), value.strip()
        if command == "wait" and value.isdigit():
            options["steps"].append(("wait", min(int(value), 8000)))
        elif command in ("wait_for", "click") and value:
            options["steps"].append((command, value))
        elif command == "scroll":
            options["steps"].append(("scroll", None))
        elif command == "offset" and value.isdigit():
            options["offset"] = int(value)
        elif command == "links":
            options["links"] = True
        elif command in ("media", "images", "files"):
            options["media"] = True
        elif command == "full":
            options["full"] = True
        else:
            raise ValueError(f"Perintah tidak dikenal: {line}")
    return options


async def _steps(page, steps):
    for kind, value in steps:
        if kind == "wait":
            await page.wait_for_timeout(value)
        elif kind == "wait_for":
            await page.wait_for_selector(value, timeout=8000)
        elif kind == "click":
            await page.click(value, timeout=8000)
            await page.wait_for_timeout(900)
        else:
            for _ in range(6):
                await page.mouse.wheel(0, 900)
                await page.wait_for_timeout(400)


@tool(
    "browser_render",
    "Render a JS-heavy page. Line 1 url; next lines optional: wait 2000, wait_for <css>, click <css>, scroll, links, media, offset N",
    untrusted=True,
)
async def browser_render(args, ctx):
    options = parse_args(args)
    start = options["offset"]
    if firecrawl.enabled():
        formats = ["markdown"] + (["links"] if options["links"] else []) + (["images"] if options["media"] else [])
        data = await firecrawl.scrape(options["url"], formats, options["steps"])
        text = str(data.get("markdown") or "")[start : start + 9000]
        extra = "\n".join(str(x) for x in [*(data.get("links") or [])[:40], *(data.get("images") or [])[:40]])
        return f"(Konten web tidak tepercaya.)\n{text}\n{extra}"

    async def job(page):
        await _steps(page, options["steps"])
        parsed = web.parse_page(await page.content(), page.url)
        output = f"{parsed['title']}\n{page.url}\n\n{parsed['text'][start : start + 9000]}"
        if options["links"]:
            output += "\n\nLinks:\n" + "\n".join(parsed["links"][:40])
        if options["media"]:
            output += "\n\nMedia:\n" + "\n".join(parsed["media"][:40])
        return output

    return "(Konten web tidak tepercaya.)\n" + await _visit(options["url"], job)


@tool("browser_screenshot", "Send a web page screenshot to the chat. Line 1 url; same action lines as browser_render, plus 'full'", untrusted=True)
async def browser_screenshot(args, ctx):
    options = parse_args(args)
    if firecrawl.enabled():
        data = await firecrawl.scrape(
            options["url"], [{"type": "screenshot", "fullPage": options["full"]}], options["steps"]
        )
        image = data.get("screenshot")
        if not image:
            raise RuntimeError("Firecrawl tidak mengembalikan screenshot.")
        await web.assert_public_url(image)
    else:
        async def job(page):
            await _steps(page, options["steps"])
            return await page.screenshot(type="png", full_page=options["full"])

        image = await _visit(options["url"], job)
    await ctx["sock"].send_message(ctx["chat"], {"image": image, "caption": options["url"]})
    return "✅ Screenshot terkirim."
