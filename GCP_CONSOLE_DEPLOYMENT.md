# Production Deployment via the GCP Console Only (No CLI)

This is a console/browser-only alternative to `DEPLOYMENT.md` — no
`gcloud` CLI, no Docker, no terminal commands on your machine at all.
Everything happens by clicking through the Google Cloud Console and
Firebase Console in your browser.

**One honest caveat up front:** Cloud Run's "build from source" feature
needs your code sitting in a Git repository it can watch (GitHub, GitLab,
Bitbucket, or Cloud Source Repositories) — there's no console button to
upload a folder of files and get a container image directly. The
workaround used throughout this guide is uploading the project to GitHub
through the **github.com website** (drag-and-drop, no `git` command needed)
and connecting that repo to Cloud Run. That's the only non-GCP website
this guide touches — everything else is `console.cloud.google.com` and
`console.firebase.google.com`.

If you'd rather avoid GitHub entirely, `DEPLOYMENT.md` (CLI-based) lets you
build straight from a local folder with `gcloud builds submit` — no repo
needed there.

**Time estimate:** 45–75 minutes.

---

## 0. Before you start

You'll need:
- A Google account
- A GitHub account (free) — https://github.com/join if you don't have one
- A credit card on file with Google Cloud (billing must be enabled to use
  Cloud Run/Build, though a small store will likely stay in the free tier)
- The project files, unzipped, on your computer

---

## 1. Firebase project setup

1. Go to https://console.firebase.google.com and sign in.
2. Click **"Add project"**, name it (e.g. `acme-store`), follow the
   prompts (Google Analytics is optional, skip it if you don't need it).
   This project doubles as your GCP project — you'll use the same one for
   every step below.
3. In the left sidebar, click **Build → Firestore Database** → **Create
   database** → choose **Native mode** → pick a location close to your
   users → **Enable**.
4. In the left sidebar, click **Build → Storage** → **Get started** →
   accept the default security rules for now → pick the same location →
   **Done**.
5. In the left sidebar, click **Build → Authentication** → **Get started**
   → under "Sign-in method", click **Email/Password** → toggle it
   **Enable** → **Save**.
6. Click the ⚙️ gear icon (top left, next to "Project Overview") →
   **Project settings**. On the **General** tab, scroll to "Your apps",
   click the **`</>`** (Web) icon → give it a nickname (e.g. "Online
   Store Web") → **Register app**. You'll see a code block with a
   `firebaseConfig` object — **copy the `apiKey` and `authDomain` values
   somewhere safe**, you'll need them in step 8.

---

## 2. Upload the project to GitHub

1. Go to https://github.com and sign in (or create an account).
2. Click the **+** icon (top right) → **New repository**.
3. Name it (e.g. `online-store`), choose **Private** (recommended — this
   is your business's code), leave everything else default → **Create repository**.
4. On the new empty repo's page, click **"uploading an existing file"**
   (the link in the setup instructions).
5. **Drag the entire contents of your unzipped project folder** into the
   browser upload area (not the folder itself — select everything *inside*
   it: `app/`, `scripts/`, `Dockerfile`, `requirements.txt`, `.gitignore`,
   `README.md`, etc.). GitHub's uploader preserves folder structure.
6. Scroll down, add a commit message like "Initial upload", click
   **Commit changes**.

**Important:** do **not** upload your `.env` file or a
`firebase/service-account.json` file if you created one for local testing
— those contain secrets. If you followed the project's `.gitignore`,
these are already excluded from what you'd normally track with `git`, but
since you're uploading manually here, just double-check you're not
dragging either of those files in. If you accidentally did, delete them
from the repo afterward (click the file in GitHub → trash icon → commit).

---

## 3. Enable required GCP APIs

1. Go to https://console.cloud.google.com and make sure the project
   selector (top left, next to "Google Cloud") shows your Firebase
   project. If not, click it and select the right one.
2. Go to **APIs & Services → Library** (use the search bar at the top if
   you don't see it in the left menu, or navigate directly to
   https://console.cloud.google.com/apis/library).
3. Search for and **Enable** each of these, one at a time (search, click
   the result, click the blue **Enable** button, wait a few seconds, go
   back to Library and search the next one):
   - **Cloud Run Admin API**
   - **Cloud Build API**
   - **Artifact Registry API**
   - **Cloud Firestore API**
   - **Secret Manager API**

Each takes 10–30 seconds to enable. You can confirm they're all on at
**APIs & Services → Enabled APIs & services** — you should see all five
listed.

### Enable billing, if you haven't

Go to **Billing** in the left menu → if it says no billing account is
linked, click **Link a billing account** and follow the prompts to add a
payment method.

---

## 4. Create a dedicated service account for Cloud Run

**Why:** instead of downloading a Firebase key file and pasting its
contents somewhere, Cloud Run can run *as* a service account with exactly
the permissions it needs, picked up automatically at runtime. Nothing to
paste, nothing to leak.

1. Go to **IAM & Admin → Service Accounts**
   (https://console.cloud.google.com/iam-admin/serviceaccounts).
2. Click **+ Create Service Account**.
3. Name it `online-store-run` (the display name can be anything readable,
   e.g. "Online Store Cloud Run") → **Create and Continue**.
4. In the "Grant this service account access to project" step, add these
   three roles one at a time (click the role dropdown, search, select,
   then click **+ Add another role** for the next one):
   - **Cloud Datastore User** (this is Firestore's underlying role name)
   - **Storage Object Admin**
   - **Firebase Authentication Admin**
5. Click **Continue**, then **Done**.

You now have a service account at
`online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com` — you'll select
it by name when creating the Cloud Run service in step 6, so you don't
need to copy this anywhere.

---

## 5. Create the app's secret key in Secret Manager

`SECRET_KEY` is the one real secret in this app's configuration. You need
a long, random string — here are three no-install ways to generate one:

- **Browser DevTools console** (works in any browser, not Google-specific):
  press F12 (or right-click → Inspect) to open DevTools, click the
  **Console** tab, type:
  ```js
  crypto.randomUUID() + crypto.randomUUID()
  ```
  and press Enter — copy the resulting string (with the dashes, doesn't
  matter, it just needs to be long and unpredictable).
- **A password manager** (1Password, Bitwarden, etc.) — use its built-in
  password generator, set length to 48+ characters, include letters/numbers.
- **Just type gibberish** — mash the keyboard for 40-50 characters. It's
  used internally by the app for signing, not something a customer ever
  sees or needs to remember.

Now store it:

1. Go to **Security → Secret Manager**
   (https://console.cloud.google.com/security/secret-manager).
2. Click **+ Create Secret**.
3. Name: `online-store-secret-key`.
4. Under "Secret value", paste the random string you generated.
5. Leave other settings default → **Create Secret**.
6. On the secret's detail page, click the **Permissions** tab → **Grant
   Access**.
7. Under "New principals", enter
   `online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com` (replace
   `YOUR_PROJECT_ID` with your actual project ID, visible at the top of
   any console page).
8. Under "Role", select **Secret Manager Secret Accessor** → **Save**.

---

## 6. Create the Cloud Run service

1. Go to **Cloud Run** (https://console.cloud.google.com/run).
2. Click **Create Service**.
3. Choose **"Continuously deploy new revisions from a source repository"**
   → click **Set up with Cloud Build**.
4. Click **Authenticate** / **Connect Repository**, choose **GitHub**, and
   follow the prompts to authorize Google Cloud Build to access your
   GitHub account (this opens a GitHub permission screen — approve it,
   optionally scoping it to just the one repo).
5. Select your `online-store` repository, branch `main` (or whichever
   branch you uploaded to).
6. Build type: it should auto-detect the **Dockerfile** in the repo root.
   If asked, set:
   - **Source location**: `/` (repo root)
   - **Build type**: Dockerfile
   - **Dockerfile location**: `/Dockerfile`
7. Click **Save**, then continue to the service configuration screen.

### Service configuration

- **Service name**: `online-store` (or a customer-specific name if you're
  running multiple stores)
- **Region**: pick one close to your users, e.g. `us-central1`
- **Authentication**: select **"Allow unauthenticated invocations"** (this
  is what makes the storefront publicly reachable — the admin panel is
  still protected separately by this app's own Firebase-Auth-based login)

Click **Container(s), Volumes, Networking, Security** to expand the
advanced settings:

**Container tab:**
- **Container port**: `8000` (matches the `Dockerfile`'s `EXPOSE 8000`)
- **Memory**: `512 MiB` is plenty to start
- **CPU**: `1`
- **Request timeout**: `60` seconds is fine
- **Minimum instances**: `0` (scales to zero when idle — cheapest option;
  raise to `1` later if you want to eliminate cold-start delay)
- **Maximum instances**: `4` (caps cost during a traffic spike; raise if needed)

**Variables & Secrets tab:**

Click **+ Add Variable** for each of these (name / value pairs):

| Name | Value |
|---|---|
| `APP_ENV` | `production` |
| `LOG_LEVEL` | `INFO` |
| `FIREBASE_PROJECT_ID` | your project ID (from step 1) |
| `FIREBASE_STORAGE_BUCKET` | `YOUR_PROJECT_ID.appspot.com` |
| `FIREBASE_WEB_API_KEY` | the `apiKey` you copied in step 1.6 |
| `FIREBASE_WEB_AUTH_DOMAIN` | the `authDomain` you copied in step 1.6 |

Then click **+ Add Secret Reference**:
- **Secret**: `online-store-secret-key`
- **Reference method**: "Exposed as environment variable"
- **Environment variable name**: `SECRET_KEY`
- **Version**: `latest`

**Deliberately leave out** `FIREBASE_CREDENTIALS_JSON` and
`FIREBASE_CREDENTIALS_PATH` — the service account (next tab) covers this
automatically.

**Security tab:**
- **Service account**: select `online-store-run` from the dropdown
  (instead of the default Compute Engine service account)

Click **Create** at the bottom. Cloud Build will now build your image from
the GitHub repo and deploy it — this takes **3–6 minutes** the first time.
You can watch progress under **Cloud Build → History**
(https://console.cloud.google.com/cloud-build/builds).

Once done, the Cloud Run service page shows a URL like
`https://online-store-xxxxxxxxxx-uc.a.run.app` at the top — **open it** to
confirm the homepage loads.

---

## 7. Deploy Firestore security rules

1. Go to https://console.firebase.google.com → your project → **Build →
   Firestore Database → Rules** tab.
2. Delete whatever's in the editor and paste the contents of this
   project's `firestore.rules` file (open it in a text editor on your
   computer, copy everything):
   ```
   rules_version = '2';

   service cloud.firestore {
     match /databases/{database}/documents {
       match /{document=**} {
         allow read, write: if false;
       }
     }
   }
   ```
3. Click **Publish**.

This denies all *direct* browser access to Firestore — correct and
expected, since this app only ever talks to Firestore server-side through
the Admin SDK (the browser never queries Firestore directly).

---

## 8. Create Firestore composite indexes

The app's product/order list queries (filtering + sorting together) need a
few composite indexes. The easiest console-only way to create them:
**visit the pages that need them and follow the error link the first
time**, or create them manually up front. Manual is more reliable, so:

1. Go to **Firestore Database → Indexes** tab → **Composite** sub-tab →
   **Create Index**.
2. Create each of these seven (repeat "Create Index" for each row):

| Collection ID | Fields (in order) | Query scope |
|---|---|---|
| `products` | `active` Ascending, `category` Ascending, `created_at` Descending | Collection |
| `products` | `active` Ascending, `category` Ascending, `subcategory` Ascending, `created_at` Descending | Collection |
| `products` | `active` Ascending, `name_lower` Ascending | Collection |
| `products` | `active` Ascending, `category` Ascending, `name_lower` Ascending | Collection |
| `products` | `active` Ascending, `category` Ascending, `subcategory` Ascending, `name_lower` Ascending | Collection |
| `products` | `active` Ascending, `stock` Ascending | Collection |
| `orders` | `status` Ascending, `created_at` Descending | Collection |

For each, click **+ Add field** to add each row of the "Fields" column,
matching the exact field name and direction shown, then **Create**. Each
index takes a minute or two to build — status shows "Building" then
"Enabled" on the Indexes tab.

**This step matters more than it might look** — skipping it (or missing
just one of these rows) doesn't cause a visible error on the storefront.
Instead, the affected filter combination silently returns zero results
(the query fails, the app catches the error, logs it, and shows an empty
"no items match" state instead of crashing) — so a category filter that
looks totally normal in the UI can quietly show nothing just because its
matching index isn't built yet. If you ever see a filter that shows 0
items despite active matching products existing, check **Cloud Run →
Logs** for a Firestore error with a "create this index" link, or come back
to this table and double-check every row was created and shows "Enabled".

**Alternative (lazier but works fine):** skip creating them manually, use
the live site normally, and whenever a filtered/sorted query needs an
index it doesn't have yet, the app logs a Firestore error containing a
direct "create this index" link — click it, it pre-fills everything, just
click Create. You'll hit at most 7 of these across normal use (product
listing, category+subcategory browsing, search, search combined with a
category/subcategory filter, low-stock, order status filter).

---

## 9. Create your first admin — console only, no script

Since this guide avoids any command line, here's the pure-console way to
grant admin access (equivalent to what `scripts/create_admin.py` does):

1. **Create the Firebase Auth user:** Firebase Console → **Authentication
   → Users** tab → **Add user** → enter their email and a password →
   **Add user**.
2. **Copy their User UID** — it's shown in the Users table right after
   creation (a long string like `a1B2c3D4e5F6...`).
3. **Add them to the admins allow-list:** Firebase Console → **Firestore
   Database → Data** tab.
   - If there's no `admins` collection yet, click **Start collection**,
     Collection ID: `admins`.
   - **Document ID**: paste the UID you copied in step 2 (don't use
     "Auto-ID" — it must be exactly their UID).
   - Add these fields:
     | Field | Type | Value |
     |---|---|---|
     | `email` | string | their email address |
     | `display_name` | string | their name (or leave blank) |
     | `created_at` | timestamp | click the clock icon, pick now |
   - Click **Save**.

They can now sign in at `https://YOUR-SERVICE-URL/admin/login` with the
email/password from step 1.

---

## 10. Set your store's branding

Sign in to the admin panel, go to **Settings** in the sidebar
(`/admin/settings`), and fill in your store name, tagline, homepage copy,
contact email/phone, WhatsApp number, Instagram URL, and currency symbol.
See `DOCUMENTATION.md` for a full field-by-field walkthrough.

## 11. Add products

Sign in, go to **Products → Add product**, and start listing real
inventory — no console/CLI needed for this, it's all in the app's own
admin UI. See `DOCUMENTATION.md` section 3 for a field-by-field guide.

---

## 12. (Optional) Custom domain

1. Go to the Cloud Run console → your service → **Custom Domains** tab (or
   from the service list, the "..." menu → **Manage Custom Domains**).
2. Click **Add Mapping**, select your service, enter your domain
   (e.g. `shop.yourdomain.com`).
3. It shows DNS records to add — go to your domain registrar's DNS
   settings and add them exactly as shown.
4. Wait for verification (a few minutes to a few hours depending on DNS
   propagation) — the mapping's status changes to a green checkmark when
   ready, and Google auto-provisions the SSL certificate.

---

## 13. Verification checklist

- [ ] Homepage loads at the Cloud Run URL (or custom domain)
- [ ] `/shop` shows products (after step 11)
- [ ] Adding an item to cart and checking out creates an order (check `/admin/orders`)
- [ ] Confirming an order in the admin panel deducts stock correctly
- [ ] `/admin/login` works and rejects wrong passwords
- [ ] A logged-out visit to `/admin` redirects to `/admin/login`
- [ ] Store settings changes appear on the public site within ~30 seconds
- [ ] Product image upload works from `/admin/products/new`

---

## Monitoring and logs (console only)

Cloud Run console → your service → **Logs** tab shows live application
logs, including full tracebacks for any unhandled error — the fastest way
to debug a 500 error without any CLI.

**Uptime check:** Cloud Console → **Monitoring → Uptime checks → Create
Uptime Check**, point it at your service URL + `/health`, set a check
frequency, and optionally add a notification channel (email) to get
alerted if the site goes down.

---

## Redeploying after code changes

Since step 6 set up **continuous deployment from your GitHub repo**, this
is now the easiest part: make your code changes, upload the changed files
to your GitHub repo the same way as step 2 (or, if you're comfortable with
git by now, `git push`), and Cloud Build automatically detects the new
commit, rebuilds, and deploys a new revision — no console clicking
required after the initial setup. Watch progress at **Cloud Build →
History**.

If you changed `firestore.rules` or need new indexes, repeat steps 7–8
manually (there's no auto-deploy for those without the CLI/Firebase CLI).

**Python version:** Cloud Build rebuilds `FROM python:3.12-slim` fresh
each time, so every redeploy picks up the latest 3.12 patch release
automatically.

---

## Troubleshooting

**Cloud Build fails** — check **Cloud Build → History**, click the failed
build, read the log. Most common cause: a typo in `requirements.txt`, or
the Dockerfile wasn't found (double-check it's at the repo root, not
nested in a subfolder from the upload).

**Site loads but shows a 500 error** — check Cloud Run's **Logs** tab.
Common causes: a typo in one of the Variables (step 6), or the service
account is missing an IAM role (step 4).

**"Firebase credentials file not found" + metadata-server warnings in
logs** — expected and harmless, as long as you didn't set
`FIREBASE_CREDENTIALS_JSON`/`PATH` as an env var (correct — see step 6).
If Firestore calls then fail with an actual permission error, re-check
step 4's three IAM roles landed on the right service account.

**"The query requires an index" error** — either wait for step 8's
indexes to finish "Building", or click the link in the error (it
pre-fills a Create Index form).

**A category (or category+search) filter on the shop page shows "No items
match that" even though matching active products exist** — this is the
same missing-index issue, just silent instead of a visible error: the app
catches the failed query and shows an empty state rather than crashing.
Check **Cloud Run → Logs** for a Firestore error mentioning an index, or
re-check step 8's table — a category-only browse and a category+search
combo each need their *own* index, so having one but not the other still
breaks the missing combination.

**Admin login says "not authorized for admin access"** — the Firebase
sign-in worked, but step 9's Firestore document either wasn't created, has
the wrong Document ID (must be the exact UID, not an auto-ID), or is in a
different Firebase project than the one Cloud Run is pointed at.

**GitHub connection fails in step 6** — make sure you approved Cloud
Build's GitHub App permissions during the OAuth prompt; if you dismissed
it, redo step 6.4 (Cloud Run → Create Service → source repository setup
has a "Manage Connected Repositories" option to retry the connection).

---

## See also

- **[README.md](./README.md)** — project overview and local setup
- **[DEPLOYMENT.md](./DEPLOYMENT.md)** — the CLI-based version of this same deployment (faster once you're comfortable with `gcloud`)
- **[DOCUMENTATION.md](./DOCUMENTATION.md)** — running the store day to day once it's deployed
- **[CUSTOMIZATION.md](./CUSTOMIZATION.md)** — reusing this codebase for a different customer/client
