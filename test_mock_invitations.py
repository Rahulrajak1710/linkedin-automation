"""Offline invitation workflow test. Never contacts LinkedIn."""
from playwright.sync_api import sync_playwright

HTML = """
<h1>Mock networking page</h1>
<div id="warning" role="alert" hidden>Maximum invitation limit reached</div>
<div id="profiles"></div>
<dialog id="confirm"><button id="send">Send</button></dialog>
<script>
let count = 0, selected;
const profiles = document.querySelector('#profiles');
for (let i = 0; i < 7; i++) {
  const row = document.createElement('div');
  const button = document.createElement('button');
  button.textContent = i === 0 ? 'Pending' : 'Connect';
  button.disabled = i === 0;
  row.textContent = 'Mock profile ' + i + ' ';
  row.append(button);
  profiles.append(row);
  button.onclick = () => {
    selected = button;
    document.querySelector('#confirm').showModal();
  };
}
document.querySelector('#send').onclick = () => {
  selected.textContent = 'Pending';
  selected.disabled = true;
  document.querySelector('#confirm').close();
  if (++count >= 3) document.querySelector('#warning').hidden = false;
};
</script>
"""

def main():
    daily_target = 5
    sent = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=False)
        try:
            context = browser.new_context(offline=True)
            page = context.new_page()
            page.set_content(HTML)
            while sent < daily_target:
                if page.get_by_role("alert").is_visible():
                    print("Maximum invitation limit reached")
                    break
                buttons = page.get_by_role("button", name="Connect", exact=True)
                if not buttons.count():
                    break
                buttons.first.click()
                page.get_by_role("button", name="Send", exact=True).click()
                sent += 1
                print(f"Mock invitation sent: {sent}")
            assert sent == 3
            assert page.get_by_role("alert").is_visible()
            assert page.get_by_role("button", name="Pending", exact=True).count() == 4
            print(f"Total simulated requests: {sent}")
            print("PASS: pending profiles skipped and limit respected")
        finally:
            browser.close()

if __name__ == "__main__":
    main()
