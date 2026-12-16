import json
import argparse
from pathlib import Path
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright, Error

BASE_DIR = Path(__file__).resolve().parent

with open(BASE_DIR / "config.json", encoding="utf-8") as file:
    config = json.load(file)

LIMIT_MESSAGES = [
    "weekly invitation limit",
    "invitation limit reached",
    "reached your invitation limit",
    "reached the maximum number of invitations"
]


def limit_reached(page):
    return any(
        page.get_by_text(message, exact=False)
        .first.is_visible()
        for message in LIMIT_MESSAGES
    )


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
            page = context.pages[0]

            page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=60000
            )

            if "/feed" not in page.url:
                print("Login required. Stopping.")
                return

            print("Login successful.")

            for title in config["job_titles"]:

                print(f"Searching for: {title}")

                query = urlencode({
                    "keywords": f"{title} {config['location']}"
                })

                page.goto(
                    "https://www.linkedin.com/search/"
                    f"results/people/?{query}",
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                for _ in range(60):

                    if page.is_closed():
                        print("Browser closed.")
                        return

                    if any(path in page.url for path in [
                        "/login",
                        "/checkpoint",
                        "/challenge"
                    ]):
                        print("Security verification required.")
                        return

                    if limit_reached(page):
                        print("Maximum invitation limit reached.")
                        return

                    page.wait_for_timeout(1000)

                print("Moving to next job title.")

            print("Networking session completed.")

        except Error as error:
            print(f"Browser error: {error}")

        finally:
            context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LinkedIn search or offline invitation test")
    parser.add_argument("--test", action="store_true", help="Run offline mock Connect/Send test")
    args = parser.parse_args()
    if args.test:
        from test_mock_invitations import main as mock_main
        mock_main()
    else:
        print("Live search mode: invitations remain manual.")
        main()
