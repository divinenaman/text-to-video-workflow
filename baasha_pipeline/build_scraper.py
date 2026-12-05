from contextlib import contextmanager
from typing import Any, Iterator, List

from playwright.sync_api import Error as PlaywrightError

from . import browser as browser_utils
from . import chatbot as Chatbot
from .logger import logging
from .prompts.splitters import markdown_parse
from . import errors

PAGE_LOAD_TIMEOUT_MS = 30_000


@contextmanager
def _page() -> Iterator[Any]:
    """Fresh headless page per call.

    Playwright sync objects are bound to the thread that created them and the
    API server handles requests on many threads, so a module-global browser
    (as the old Selenium driver was) is not safe here.
    """
    with browser_utils.session() as browser:
        page = browser.new_page()
        page.set_default_navigation_timeout(PAGE_LOAD_TIMEOUT_MS)
        yield page


def _goto(page: Any, url: str) -> None:
    try:
        page.goto(url, wait_until="domcontentloaded")
    except PlaywrightError as e:
        # A slow page is still worth scraping with whatever has loaded.
        logging.warning(f"build_scraper: navigation to {url} incomplete: {e}")


def _run_js(page: Any, body: str) -> Any:
    """Run a script body that ends in ``return ...`` (Selenium execute_script semantics)."""
    return page.evaluate(f"() => {{\n{body}\n}}")


def generate_js_query(chatbot, link, html, task):
    """
    Generate JavaScript query using LLM.
    """

    build_scraper_prompt = """Given below is an HTML page from which data needs to be retrieved. Given a task which describes the content needed -- fetch it from the HTML or generate content after analyzing the page, to achieve this systematically create js code to perform following tasks: \nTask: \n1. create a function named `onloadComplete`, which checks the content to be scraped is ready and scrolls the page slowly to the end of the page to load all the content. \n2. create a function named `nextPage`, which clicks the next page button. \n2. create a function `fetchContent`, which fetches the content described and formats in the exact manner as described. Retrieve all the relevant content in the required format.\nFor reliability add null checks during for query selectors. Format the above 3 output as s single js file, in the global window variable add a new key named `scraperData` of type object with keys and values as `onloadComplete`, `nextPage` and `fetchContent`. Enclosed the output in ```javascript. \n\nContent to be scraped from HTML: """

    p = build_scraper_prompt + task + "\n\nHTML to be scraped: " + html
    retry = 3
    out = None
    result = None

    while retry > 0:
        logging.info("building-scraper")
        res = chatbot.fetch_text(p)
        out = markdown_parse(res, lang="javascript")
        result = None

        if out:
            logging.info("validating-scraper")
            result = run_scraper(link, out, pages=1)

        if result and len(result) > 0:
            return (out, result[0])

        logging.info("building-generic-scraper: retrying")
        retry -= 1

    return (out, None)


def fetch_and_clean_html(url: str, timeout: int = 5) -> str:
    """
    Fetch the rendered <body> HTML of a page (first 5000 chars).
    """

    with _page() as page:
        _goto(page, url)
        page.wait_for_timeout(timeout * 1000)
        html = page.inner_html("body")

    if len(html) > 5000:
        html = html[0:5000]

    return html


def run_scraper(url: str, scraper_script: str, pages: int) -> List[Any]:

    fetch_content = scraper_script + "\nreturn scraperData.fetchContent()"
    onload_content = scraper_script + "\nreturn scraperData.onloadComplete()"
    next_page = scraper_script + "\nreturn scraperData.nextPage()"

    result: List[Any] = []

    with _page() as page:
        _goto(page, url)
        page.wait_for_timeout(5000)

        for i in range(pages):
            if i > 0:
                _run_js(page, next_page)
                page.wait_for_timeout(10000)
            _run_js(page, onload_content)
            data = _run_js(page, fetch_content)
            result.append(data)

    return result


@errors.log_ctx_errors
def scrape_page(chatbot, task, link):
    html = fetch_and_clean_html(link, timeout=20)
    out, scraped = generate_js_query(chatbot, link, html, task)

    if not out:
        return None

    return scraped


def build_and_run_generic_scraper(task, link, pages=3):
    chatbot = Chatbot.ChatInterface("gemini-2.0-flash")
    chatbot.new_conversation()

    html = fetch_and_clean_html(link)
    out, _ = generate_js_query(chatbot, link, html, task)

    if not out:
        logging.warning("scrape script not generated / empty")
        return None, None

    result = run_scraper(link, out, pages)

    return result, out


if __name__ == "__main__":

    # t = "fetch the video-link and descriptions of the displayed videos and format as JSON array with keys video_link and desp"

    chatbot = Chatbot.ChatInterface("gemini-1.5-flash")
    chatbot.new_conversation()

    # u = "https://www.istockphoto.com/videos/ai?page=1"

    # html = fetch_and_clean_html(u)
    # out = generate_js_query(chatbot, u, html, t)

    q = "What is the SCO submit ?"
    link = lambda x: f"https://duckduckgo.com/?q={x.replace(' ', '+')}&ia=web"
    summary = scrape_page(
        chatbot,
        "fetch summary text from top 5 links along with any summarized text / information about the search query and output as a single paragraph",
        link(q),
    )

    print(summary)

    # result = run_scraper(u, out)
