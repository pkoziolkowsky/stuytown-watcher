"""
StuyTown Affordable Housing Watcher (high-frequency edition)
------------------------------------------------------------
Runs as ONE long session each morning on GitHub's servers:

  - starts around 6:30 AM New York time
  - from 6:45 AM, reloads https://affordable-housing.stuytown.com/apartments/
    every ~15 seconds in an invisible (headless) browser so the
    JavaScript-loaded listings actually render
  - the moment the apartment count is greater than 0, sends an URGENT
    phone alert via ntfy.sh (free push-notification service), and keeps
    re-alerting every 3 minutes while the listing stays up
  - shuts itself down after 10:20 AM New York time

If the page changes in some other way (layout, wording), it sends one
normal "worth a look" alert, at most every 30 minutes.

State (what the page looked like) is stored in last_state.txt and committed
back to the repo at the end of each morning.
"""

import hashlib
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

URL = "https://affordable-housing.stuytown.com/apartments/"
STATE_FILE = "last_state.txt"
TEXT_FILE = "last_full_text.txt"
HEARTBEAT_FILE = "heartbeat.txt"

NY = ZoneInfo("America/New_York")
WATCH_START = dtime(6, 45)   # begin hammering refreshes
WATCH_END = dtime(10, 20)    # stop for the day
CHECK_SECONDS = 15           # pause between reloads
REALERT_SECONDS = 180        # repeat urgent alert while a unit is live
PAGE_CHANGE_COOLDOWN = 1800  # min seconds between "page changed" alerts

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()


def now_ny() -> datetime:
    return datetime.now(NY)


def notify(title: str, message: str, priority: str = "high", tags: str = "house") -> None:
    if not NTFY_TOPIC:
        print("WARNING: NTFY_TOPIC is not set -- no notification sent.")
        return
    req = urllib.request.Request(
        url=f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": priority,
            "Tags": tags,
            "Click": URL,  # tapping the notification opens the listings page
        },
        method="POST",
    )
    urllib.request.urlopen(req, timeout=15)
    print(f"[{now_ny():%H:%M:%S}] Notification sent: {title}")


def extract_signal(text: str):
    """Pull out just the part of the page that matters.

    Returns (count, listing_section). Ignoring the rest of the page avoids
    false alarms from cookie banners and footer noise.
    """
    m = re.search(r"(\d+)\s+Apartments?\s+Available", text, re.IGNORECASE)
    count = int(m.group(1)) if m else None

    section = text
    if m:
        section = text[m.end():]
    cut = re.search(r"212\.253\.3680|Sign Up for Future", section)
    if cut:
        section = section[: cut.start()]
    return count, section.strip()


def signature_of(count, section) -> str:
    return f"{count}|{hashlib.sha256(section.encode()).hexdigest()[:16]}"


def extract_links(page) -> list:
    """Grab direct listing/application links from the page, if any.

    Individual listings live under /apartments/<something>, so any link
    deeper than the main /apartments/ page (or containing 'apply') is
    worth putting straight into the alert.
    """
    try:
        hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    except Exception:
        return []
    found = []
    for h in hrefs:
        clean = h.split("#")[0].rstrip("/")
        low = clean.lower()
        if "affordable-housing.stuytown.com" not in low:
            continue
        path = low.split("affordable-housing.stuytown.com", 1)[1]
        if (path.startswith("/apartments/") and len(path) > len("/apartments/")) or "apply" in path:
            if clean not in found:
                found.append(clean)
    return found[:5]


def urgent_message(count: int, section: str, links: list) -> str:
    body = f"GO NOW: {URL}"
    if links:
        body += "\n\nDirect link(s):\n" + "\n".join(links)
    if section:
        body += "\n\n" + section[:500]
    return body


def load_baseline() -> str:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def save_state(signature: str, text: str) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        f.write(signature)
    with open(TEXT_FILE, "w", encoding="utf-8") as f:
        f.write(text)
    # Daily heartbeat commit keeps GitHub from auto-disabling the schedule
    # after 60 days of no repo activity.
    with open(HEARTBEAT_FILE, "w", encoding="utf-8") as f:
        f.write(f"last watch session ended {now_ny():%Y-%m-%d %H:%M} NY time\n")


def single_check() -> None:
    """One page load + comparison. Used for manual runs (baseline/testing)."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(3000)
        text = page.inner_text("body")
        links = extract_links(page)
        browser.close()
    count, section = extract_signal(text)
    sig = signature_of(count, section)
    baseline = load_baseline()
    print(f"Single check: count={count}, changed={bool(baseline) and sig != baseline}")
    if count is not None and count > 0:
        notify(
            f"\U0001F6A8 {count} StuyTown apartment(s) AVAILABLE",
            urgent_message(count, section, links),
            priority="urgent",
            tags="rotating_light,house",
        )
    save_state(sig, text)


def watch_loop() -> None:
    """The main morning session: reload every ~15s until the window closes."""
    # Wait (cheaply) until the watch window opens.
    while now_ny().time() < WATCH_START:
        if now_ny().time() > WATCH_END:
            break
        time.sleep(60)

    if now_ny().time() > WATCH_END:
        print("Outside the 6:45-10:20 AM NY window -- nothing to do today.")
        return

    baseline = load_baseline()
    last_sig = baseline
    last_text = ""
    last_urgent = 0.0
    last_change_alert = 0.0
    checks = 0
    errors_in_a_row = 0

    with sync_playwright() as p:
        browser = None
        page = None
        while now_ny().time() <= WATCH_END:
            try:
                if page is None:
                    browser = p.chromium.launch()
                    page = browser.new_page(
                        user_agent=(
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/126.0 Safari/537.36"
                        )
                    )
                    page.goto(URL, wait_until="networkidle", timeout=60000)
                else:
                    page.reload(wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(1500)
                text = page.inner_text("body")
                errors_in_a_row = 0
            except Exception as e:
                errors_in_a_row += 1
                print(f"[{now_ny():%H:%M:%S}] Load error ({errors_in_a_row}): {e}")
                # Rebuild the browser from scratch and keep going.
                try:
                    if browser:
                        browser.close()
                except Exception:
                    pass
                browser = None
                page = None
                if errors_in_a_row >= 20:
                    raise  # let the workflow fail so the backup run takes over
                time.sleep(30)
                continue

            checks += 1
            count, section = extract_signal(text)
            sig = signature_of(count, section)
            last_text = text
            now = time.monotonic()

            if count is not None and count > 0:
                if now - last_urgent >= REALERT_SECONDS:
                    notify(
                        f"\U0001F6A8 {count} StuyTown apartment(s) AVAILABLE",
                        urgent_message(count, section, extract_links(page)),
                        priority="urgent",
                        tags="rotating_light,house",
                    )
                    last_urgent = now
            elif last_sig and sig != last_sig:
                if now - last_change_alert >= PAGE_CHANGE_COOLDOWN:
                    notify(
                        "StuyTown page changed",
                        f"The apartments page content changed (count now: "
                        f"{count}). Worth a look: {URL}",
                        priority="high",
                        tags="eyes",
                    )
                    last_change_alert = now

            if checks % 40 == 0:
                print(f"[{now_ny():%H:%M:%S}] {checks} checks, count={count}")

            last_sig = sig
            time.sleep(CHECK_SECONDS)

        if browser:
            browser.close()

    if last_text:
        save_state(last_sig, last_text)
    print(f"Window closed after {checks} checks. Done for today.")


def main() -> None:
    if os.environ.get("TEST_NOTIFY", "").lower() == "true":
        notify(
            "Test: StuyTown watcher is working",
            "This is a test alert. Real alerts will look like this and "
            "tapping them opens the StuyTown listings page.",
            priority="urgent",
            tags="white_check_mark",
        )
        return

    # A manual run outside the morning window just does one check
    # (useful for saving the first baseline). Scheduled runs do the
    # full high-frequency morning session.
    manual = os.environ.get("GITHUB_EVENT_NAME", "") == "workflow_dispatch"
    if manual and not (WATCH_START <= now_ny().time() <= WATCH_END):
        single_check()
    else:
        watch_loop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fatal error: {e}", file=sys.stderr)
        sys.exit(1)
