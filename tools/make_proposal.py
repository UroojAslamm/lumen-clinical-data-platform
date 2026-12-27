"""Print docs/proposal.pdf: python tools/make_proposal.py [path to Chromium]"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def main() -> None:
    browser_path = sys.argv[1] if len(sys.argv) > 1 else None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=browser_path)
        page = browser.new_page()
        page.goto((HERE / "proposal.html").as_uri())
        page.evaluate("document.fonts.ready")
        page.pdf(
            path=HERE.parent / "docs" / "proposal.pdf",
            prefer_css_page_size=True,
            print_background=True,
        )
        browser.close()


if __name__ == "__main__":
    main()
