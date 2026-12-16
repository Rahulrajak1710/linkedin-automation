import json
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

with open("config.json", encoding="utf-8") as file:
    config = json.load(file)

LIMIT_MESSAGES = [
    "you've reached the weekly invitation limit",
    "you’ve reached the weekly invitation limit",
    "weekly invitation limit",
    "invitation limit reached",
    "you've reached your invitation limit"
]


def limit_reached(page):
    for message in LIMIT_MESSAGES:
        if page.get_by_text(
            message, exact=False
        ).first.is_visible():
            return True
    return False


def main():
    print("Starting LinkedIn networking")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir="./linkedin_profile",
            channel="chrome",
            headless=False,
            no_viewport=True
        )

        page = context.pages[0]
        page.goto("https://www.linkedin.com/")

        input("Complete login and press Enter: ")

        try:
            for title in config["job_titles"]:

                print(f"Searching for: {title}")

                query = urlencode({
                    "keywords": (
                        f"{title} {config['location']}"
                    )
                })

                page.goto(
                    "https://www.linkedin.com/search/"
                    f"results/people/?{query}"
                )

                print("Select relevant people manually.")
                print("Press Enter to open the next search.")

                input()

                if limit_reached(page):
                    print("Maximum invitation limit reached")
                    return

            print("Networking session completed")

        finally:
            context.close()


if __name__ == "__main__":
    main()