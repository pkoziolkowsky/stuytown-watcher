# StuyTown Affordable Housing Watcher — Setup Guide

This watches https://affordable-housing.stuytown.com/apartments/ every
~15 SECONDS from 6:45 AM to 10:20 AM New York time, every day, from
GitHub's free servers. Your computer stays off. When an apartment appears,
your phone gets an URGENT alert within seconds (repeated every 3 minutes
until the listing is gone), and tapping the alert opens the listings page.

How: one long "watch session" starts on GitHub's servers each morning and
keeps reloading the page until the window closes. Backup sessions queue up
behind it every 30 minutes, so if the main one ever crashes, coverage
resumes automatically.

Your private alert channel name (keep it handy, treat it like a password):

    stuytown-peter-37cd4475

---

## Part 1 — Phone app (5 minutes)

1. On your phone, install the free app **ntfy** (App Store / Google Play).
   It's the messenger that delivers the alerts.
2. Open ntfy, tap **+** (Add subscription / Subscribe to topic).
3. Type the channel name exactly: `stuytown-peter-37cd4475` and subscribe.
4. In your phone settings, allow ntfy to send notifications, and set its
   notifications to bypass Do Not Disturb / silent mode if offered —
   these alerts fire in the early morning and you want them loud.

## Part 2 — GitHub account (3 minutes)

1. Go to https://github.com/signup and create a free account
   (any email works; pick any username).
2. Verify your email when GitHub asks.

## Part 3 — Create the watcher (7 minutes)

1. Once signed in, go to https://github.com/new
2. Repository name: `stuytown-watcher`
3. Choose **Public** (this keeps it 100% free with unlimited run time —
   there's nothing personal in these files; your channel name is stored
   separately as a secret in step 4).
4. Click **Create repository**.
5. On the next page, click the link that says **"uploading an existing
   file"**. Drag ALL the files from the unzipped `stuytown-watcher` folder
   into the upload box — including the `.github` folder. Click
   **Commit changes**.
   - If the `.github` folder refuses to drag in: click **Add file →
     Create new file**, type `.github/workflows/check.yml` as the name,
     and copy-paste the contents of that file into the editor, then commit.
6. Now store your alert channel name where the watcher can find it:
   - Click **Settings** (top of the repo page)
   - Left sidebar: **Secrets and variables → Actions**
   - Click **New repository secret**
   - Name: `NTFY_TOPIC`
   - Secret: `stuytown-peter-37cd4475`
   - Click **Add secret**.

## Part 4 — Turn it on and test (2 minutes)

1. Click the **Actions** tab at the top of the repo. If GitHub shows a
   button about enabling workflows, click it.
2. In the left sidebar click **StuyTown Watcher**, then the
   **Run workflow** dropdown on the right.
3. Check the box **"Send a test phone notification"** and click
   **Run workflow**. Within a minute or two your phone should buzz with a
   test alert. That's the whole system proven end-to-end.
4. Run it once more WITHOUT the test box checked — this saves the
   "baseline" (what the page looks like today). From now on it runs
   itself every morning.
   (Tip: do this outside the 6:45–10:20 AM window and it finishes in
   about a minute; inside the window it starts a full watch session.)

---

## What to expect

- **Normal mornings:** nothing. Silence means "still 0 apartments."
- **The morning it matters:** an urgent alert titled
  "🚨 N StuyTown apartment(s) AVAILABLE", repeating every ~3 minutes
  while the listing is up. Tap it, apply immediately.
- **Timing:** during the 6:45–10:20 AM session the page is checked every
  ~15 seconds, so alerts arrive within about a minute of a posting. The
  session's daily START time can drift a bit (GitHub's scheduler), which
  is why it begins at 6:30–6:45 rather than 6:59.

## If something breaks

- GitHub emails your account address automatically if a run fails.
- The **Actions** tab shows every run — green check = worked.
- GitHub pauses schedules after ~60 days without repo activity; the
  watcher writes itself a daily "heartbeat" to prevent that. If you ever
  get an email saying workflows were disabled, just click re-enable.
