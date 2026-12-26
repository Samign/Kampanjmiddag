"""One shared headless Chromium, started on first use (only Coop and script-built recipe pages need it)."""

from contextlib import asynccontextmanager

from playwright.async_api import async_playwright

_SKIP = {"image", "media", "font", "stylesheet"}


class Browser:
    def __init__(self):
        self._playwright = self._browser = self._context = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    @asynccontextmanager
    async def page(self):
        if self._context is None:
            self._playwright = self._playwright or await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(args=["--disable-dev-shm-usage"])
            self._context = await self._browser.new_context(locale="sv-SE")
            await self._context.route("**/*", self._route)
        page = await self._context.new_page()
        try:
            yield page
        finally:
            await page.close()

    @staticmethod
    async def _route(route):
        if route.request.resource_type in _SKIP:
            await route.abort()
        else:
            await route.continue_()
