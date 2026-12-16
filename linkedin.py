import json
from pathlib import Path
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright, Error

BASE_DIR = Path(__file__).resolve().parent

with open(BASE_DIR / "config.json", encoding="utf-8") as file:
    config = json.load(file)

LIMIT_MESSAGES = [
    "you've reached the weekly invitation limit",
    "you’ve reached the weekly invitation limit",
    "weekly invitation limit",
    "invitation limit reached",
    "you've reached your invitation limit"
]


def limit_reached(page):
    if page.is_closed():
        return False

    for message in LIMIT_MESSAGES:
        if page.get_by_text(
            message, exact=False
        ).first.is_visible():
            return True

    return False


def get_active_page(context):
    pages = [
        page for page in context.pages
        if not page.is_closed()
    ]

    return pages[-1] if pages else None


def main():
    print("Starting LinkedIn networking")

    with sync_playwright() as p:

        context = p.chromium.launch_persistent_context(
            user_data_dir=str(BASE_DIR / "linkedin_profile"),
            channel="chrome",
            headless=False,
            no_viewport=True
        )

        try:
            page = get_active_page(context)

            if page is None:
                page = context.new_page()

            page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=60000
            )

            print("Complete login if required.")
            print("Wait until the LinkedIn feed is visible.")

            input("After successful login, press Enter: ")

            page = get_active_page(context)

            if page is None:
                print("Chrome has been closed.")
                return

            if "/feed" not in page.url:
                print("Login not completed.")
                print("Please restart and complete login.")
                return

            print("Login successful.")

            for title in config["job_titles"]:

                page = get_active_page(context)

                if page is None:
                    print("Chrome has been closed.")
                    return

                if limit_reached(page):
                    print("Maximum invitation limit reached.")
                    return

                print(f"\nSearching for: {title}")

                query = urlencode({
                    "keywords": (
                        f"{title} {config['location']}"
                    )
                })

                url = (
                    "https://www.linkedin.com/search/"
                    f"results/people/?{query}"
                )

                page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                if "/login" in page.url or "/checkpoint" in page.url:
                    print("Login or security verification required.")
                    print("Stopping networking session.")
                    return

                print("Search page opened successfully.")
                print("Send connection requests manually.")

                input("Press Enter for the next search: ")

                page = get_active_page(context)

                if page is None:
                    print("Chrome has been closed.")
                    return

                if limit_reached(page):
                    print("Maximum invitation limit reached.")
                    return

            print("Networking session completed.")

        except KeyboardInterrupt:
            print("Stopped by user.")

        except Error as error:
            print(f"Browser error: {error}")

        finally:
            try:
                context.close()
            except Error:
                pass


if __name__ == "__main__":
    main()