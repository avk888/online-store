# Production Deployment Guide — Google Cloud Run

This is the detailed, step-by-step version of the "Part 2" deployment
section in `README.md` — every command explained, with what output to
expect, verification checkpoints along the way, and troubleshooting for the
most common snags. Follow it top to bottom the first time; after that,
jump to "Redeploying after code changes" at the end for routine updates.

**Time estimate:** 45–90 minutes for a first-time deployment, most of it
waiting on `gcloud` commands rather than active work.

---

## 0. Before you start

You'll need:
- The project code (this repo)
- A Google account
- A credit card on file with Google Cloud (required to enable billing, even
  though this deployment will likely stay within the free tier for low
  traffic — see "Cost expectations" at the end)
- About an hour of uninterrupted time for the first deployment

---

## 1. Install and set up the gcloud CLI

### 1a. Install

**Windows:**
1. Download the installer: https://cloud.google.com/sdk/docs/install
2. Run `GoogleCloudSDKInstaller.exe`, accept defaults
3. At the end it offers to open a terminal and run `gcloud init` automatically — let it

**macOS:**
```bash
brew install --cask google-cloud-sdk
```

**Linux:**
```bash
curl https://sdk.cloud.google.com | bash
exec -l $SHELL
```

### 1b. Verify the install

```bash
gcloud --version
```
Expected output: a version block starting with `Google Cloud SDK <version>`.
If you get `command not found`, close and reopen your terminal (PATH
changes need a fresh shell), or on Windows re-run the installer and check
it added itself to PATH.

### 1c. Authenticate

```bash
gcloud init
```
This walks you through:
1. Logging in (opens a browser window — sign in with the Google account
   tied to your Firebase project)
2. Picking a cloud project — **choose your existing Firebase project**,
   don't create a new one (a Firebase project already is a GCP project)
3. Optionally picking a default region — pick one close to your users, e.g.
   `us-central1`, `europe-west1`, `asia-south1`. Write this down; you'll
   use it in every command below.

Verify it picked the right project:
```bash
gcloud config get-value project
```
Expected output: your Firebase project ID (e.g. `my-store-a1b2c`), not
`(unset)`. If it's wrong:
```bash
gcloud config set project YOUR_PROJECT_ID
```

### 1d. Enable billing (if not already)

1. Go to https://console.cloud.google.com/billing
2. If your project isn't linked to a billing account, click **"Link a
   billing account"** and follow the prompts to add a payment method

Verify billing is linked:
```bash
gcloud billing projects describe YOUR_PROJECT_ID
```
Expected: `billingEnabled: true` somewhere in the output.

---

## 2. Install the Firebase CLI

This is separate from `gcloud` — it's needed specifically for deploying
Firestore indexes and security rules.

```bash
npm install -g firebase-tools
```
(Requires Node.js — if you don't have it, get it from https://nodejs.org
first, any recent LTS version is fine.)

```bash
firebase --version
firebase login
```
`firebase login` opens a browser to authenticate, same Google account as
before.

---

## 3. Enable the required GCP APIs

From the project root, in your terminal:

```bash
gcloud config set project YOUR_PROJECT_ID

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com
```

This takes 30–60 seconds. No output means success; it returns silently to
the prompt. Verify:
```bash
gcloud services list --enabled | grep -E "run|cloudbuild|artifactregistry|firestore|secretmanager"
```
Expected: five lines, one per API, each ending in `.googleapis.com`.

**If this fails** with a permissions error, your Google account needs the
`Editor` or `Owner` IAM role on the project — check
https://console.cloud.google.com/iam-admin/iam and grant yourself the role
(or ask whoever owns the project to).

---

## 4. Create a dedicated service account for Cloud Run

**Why:** rather than baking a downloadable Firebase service-account key
into the container (a secret that can leak), Cloud Run runs *as* this
service account, and the app picks up its credentials automatically at
runtime via Application Default Credentials. Nothing to rotate, nothing to
accidentally commit to git.

```bash
gcloud iam service-accounts create online-store-run \
  --display-name="Online Store (Cloud Run)"
```
Expected output: `Created service account [online-store-run]`.

Now grant it exactly the permissions it needs (principle of least
privilege — not `Editor`/`Owner`):

```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/datastore.user"

gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"

gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/firebaseauth.admin"
```

Each command prints the full updated IAM policy (long JSON-ish output) —
that's normal, not an error. Verify the three roles landed:
```bash
gcloud projects get-iam-policy YOUR_PROJECT_ID \
  --flatten="bindings[].members" \
  --filter="bindings.members:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --format="table(bindings.role)"
```
Expected: three rows — `roles/datastore.user`, `roles/storage.objectAdmin`,
`roles/firebaseauth.admin`.

**What each role does:**

| Role | Why the app needs it |
|---|---|
| `roles/datastore.user` | Read/write Firestore (products, orders, categories, settings) |
| `roles/storage.objectAdmin` | Upload/manage product images in Firebase Storage |
| `roles/firebaseauth.admin` | Verify admin sign-in tokens and issue session cookies |

---

## 5. Store the app's secret key in Secret Manager

`SECRET_KEY` is the one real secret in this app's configuration — everything
else in `.env` is either public-safe (the Firebase web config) or just an
identifier (project ID, bucket name).

Generate a strong random key and store it directly in Secret Manager
(never write it to a file or paste it into a `--set-env-vars` flag, which
can leak into shell history and logs):

```bash
python -c "import secrets; print(secrets.token_hex(32))" | gcloud secrets create online-store-secret-key --data-file=-
```
Expected output: `Created version [1] of the secret [online-store-secret-key].`

Grant the Cloud Run service account permission to read it:
```bash
gcloud secrets add-iam-policy-binding online-store-secret-key \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

Verify the secret exists (this does **not** print the value — it just
confirms it's there):
```bash
gcloud secrets describe online-store-secret-key
```

---

## 6. Build the container image

This uses Cloud Build, so nothing builds on your machine — you don't need
Docker installed locally for this step.

First, create an Artifact Registry repository to hold the image (one-time
setup):
```bash
gcloud artifacts repositories create online-store \
  --repository-format=docker \
  --location=us-central1 \
  --description="Online Store container images"
```
Replace `us-central1` with your chosen region from step 1c — **use the
same region consistently in every command from here on.**

Expected output: `Created repository [online-store].`

Now build and push the image:
```bash
gcloud builds submit --tag us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest
```
This uploads your project source (respecting `.dockerignore`), builds it
in the cloud using the project's `Dockerfile`, and pushes the resulting
image to Artifact Registry. Expect this to take **2–5 minutes** the first
time. You'll see build log output streaming, ending with:
```
DONE
-------------------------------------------------------------------------
ID                                    CREATE_TIME    ...   STATUS
<build-id>                            ...                  SUCCESS
```

**If it fails**, scroll up in the log output for the actual error (usually
a `pip install` failure — check `requirements.txt` for typos, or a
`Dockerfile` syntax issue).

Verify the image landed:
```bash
gcloud artifacts docker images list us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store
```
Expected: one row showing the `app` image.

---

## 7. Deploy to Cloud Run

```bash
gcloud run deploy online-store \
  --image=us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest \
  --region=us-central1 \
  --service-account=online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com \
  --allow-unauthenticated \
  --min-instances=0 \
  --max-instances=4 \
  --memory=512Mi \
  --cpu=1 \
  --timeout=60 \
  --set-env-vars="APP_ENV=production,LOG_LEVEL=INFO,FIREBASE_PROJECT_ID=YOUR_PROJECT_ID,FIREBASE_STORAGE_BUCKET=YOUR_PROJECT_ID.appspot.com,FIREBASE_WEB_API_KEY=your-web-api-key,FIREBASE_WEB_AUTH_DOMAIN=YOUR_PROJECT_ID.firebaseapp.com" \
  --set-secrets="SECRET_KEY=online-store-secret-key:latest"
```

**Before running this**, replace:
- `YOUR_PROJECT_ID` (appears 4 times) — your actual Firebase/GCP project ID
- `us-central1` (appears 3 times) — your chosen region
- `your-web-api-key` — the `apiKey` from Firebase Console → Project
  Settings → General → Your apps → Web app (the same one you put in your
  local `.env`'s `FIREBASE_WEB_API_KEY`)

This takes **1–2 minutes**. Expected output ends with:
```
Service [online-store] revision [online-store-00001-xyz] has been deployed
and is serving 100 percent of traffic.
Service URL: https://online-store-xxxxxxxxxx-uc.a.run.app
```

**Copy that Service URL** — that's your live storefront. Open it in a
browser now to confirm the homepage loads (it'll show the default "Online
Store" branding and an empty catalog until you seed data / set branding).

### What each flag means

| Flag | Purpose |
|---|---|
| `--allow-unauthenticated` | Makes the storefront publicly reachable (required for a public shop — Cloud Run's own IAM is separate from this app's admin login, which is still protected by Firebase Auth) |
| `--min-instances=0` | Scales to zero when idle — pay nothing for idle time, at the cost of a cold-start delay (~2-5s) on the first request after a quiet period. Set to `1` to eliminate cold starts, at the cost of paying for an always-on instance |
| `--max-instances=4` | Caps concurrent instances so a traffic spike (or bug) can't run up an unbounded bill. Raise if you expect more concurrency |
| `--memory=512Mi` / `--cpu=1` | Per-instance resources — plenty for this app's workload; raise if logs show out-of-memory errors |
| `--set-secrets` | Injects `SECRET_KEY` from Secret Manager as an env var at runtime, never written to the image or deploy config |

**Note what's deliberately absent:** no `FIREBASE_CREDENTIALS_JSON` or
`FIREBASE_CREDENTIALS_PATH` — the attached service account (step 4) handles
that automatically.

---

## 8. Deploy Firestore indexes and security rules

From the project root:
```bash
firebase deploy --only firestore --project YOUR_PROJECT_ID
```

Expected output ends with:
```
✔  Deploy complete!
```

This applies:
- `firestore.indexes.json` — the composite indexes the app's product/order
  queries need (without these, filtered/sorted queries return a clear
  error with a console link — this step avoids hitting that error at all)
- `firestore.rules` — denies all *direct* client access to Firestore, since
  this app only ever talks to Firestore server-side through the Admin SDK

**Verify** at https://console.firebase.google.com → your project →
Firestore Database → Indexes tab — you should see 7 composite indexes,
each showing status **"Enabled"** (may briefly show "Building" for a
minute after first deploy).

---

## 9. Create your first admin user

The admin panel has no self-service signup by design. Two ways to do this
against the production project:

**Option A — from your local machine**, if your local `.env` already
points at the same `FIREBASE_PROJECT_ID` and you have
`firebase/service-account.json` in place:
```bash
python -m scripts.create_admin owner@yourstore.com --name "Store Owner"
```

**Option B — from Cloud Shell** (no local setup needed): open
https://console.cloud.google.com, click the Cloud Shell icon (`>_`) in the
top bar, then:
```bash
git clone <your-repo-url>   # or upload the project zip via Cloud Shell's upload button
cd online-store
pip install -r requirements.txt --break-system-packages
python -m scripts.create_admin owner@yourstore.com --name "Store Owner"
```
Cloud Shell runs as your logged-in user, which needs Firebase Auth admin
permission on the project (if you're the project owner, you already have
this).

Either way, expected output:
```
Granted admin access to owner@yourstore.com (uid=...).
They can now sign in at /admin/login with their Firebase Auth password.
```

**Note:** this grants access to an *existing* Firebase Auth user — if
`owner@yourstore.com` doesn't have a Firebase Auth account yet, create one
first at Firebase Console → Authentication → Users → Add user.

Sign in at `https://YOUR-SERVICE-URL/admin/login`.

---

## 10. Set your store's branding

Once signed in, go to `https://YOUR-SERVICE-URL/admin/settings` and fill in
your real store name, tagline, homepage headline/subtext, footer text,
contact email/phone, and currency symbol. This replaces the generic
"Online Store" defaults everywhere on the public site.

## 11. (Optional) Seed sample data, or add real products

```bash
python -m scripts.seed_data   # sample data, same Option A/B as step 9
```
Or just start adding real products at `/admin/products/new`.

---

## 12. (Optional) Custom domain

```bash
gcloud run domain-mappings create \
  --service=online-store \
  --domain=shop.yourdomain.com \
  --region=us-central1
```

This prints DNS records (usually `A`/`AAAA` records, or a `CNAME` for a
subdomain) — add those at your domain registrar. Propagation and SSL
certificate provisioning typically takes anywhere from a few minutes to a
few hours. Check status:
```bash
gcloud run domain-mappings describe --domain=shop.yourdomain.com --region=us-central1
```
Look for `status: True` under `conditions` with type `Ready`.

---

## 13. Verification checklist

Before calling it done, confirm:

- [ ] Homepage loads at the Cloud Run URL (or custom domain)
- [ ] `/shop` shows products (after step 11)
- [ ] Adding an item to cart and checking out creates an order (check `/admin/orders`)
- [ ] Confirming an order in the admin panel deducts stock correctly
- [ ] `/admin/login` works and rejects wrong passwords
- [ ] A logged-out visit to `/admin` redirects to `/admin/login` (not a 500 error or exposed data)
- [ ] Store settings changes at `/admin/settings` appear on the public site within ~30 seconds
- [ ] Product image upload works from `/admin/products/new`

---

## Monitoring and logs

**View live logs:**
```bash
gcloud run services logs read online-store --region=us-central1 --limit=50
```

**Or in the console:** https://console.cloud.google.com/run → click
`online-store` → **Logs** tab. This is the fastest way to debug a 500 error
— the app logs a full traceback for any unhandled exception (see
`app/main.py`'s exception handlers).

**Set up an uptime check** (optional but recommended): Cloud Console →
Monitoring → Uptime Checks → Create, point it at `/health` (the app
exposes a lightweight health endpoint), get alerted if the service goes down.

---

## Redeploying after code changes

```bash
gcloud builds submit --tag us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest
gcloud run deploy online-store \
  --image=us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest \
  --region=us-central1
```

Cloud Run keeps the previous revision around, so if the new one has a
problem you can instantly roll back:
```bash
gcloud run services list --region=us-central1   # confirm current traffic split
gcloud run revisions list --service=online-store --region=us-central1
gcloud run services update-traffic online-store --region=us-central1 --to-revisions=PREVIOUS_REVISION_NAME=100
```

If you changed Firestore indexes or rules, redeploy those too:
```bash
firebase deploy --only firestore --project YOUR_PROJECT_ID
```

**Python version:** each rebuild pulls `python:3.12-slim` fresh (Cloud
Build doesn't cache the base image indefinitely), so redeploys
automatically pick up the latest 3.12.x patch release — nothing for you to
track manually.

---

## Cost expectations

Cloud Run's free tier includes roughly 2 million requests, 360,000
GB-seconds of memory, and 180,000 vCPU-seconds per month at no charge — a
low-traffic store easily stays within this with `--min-instances=0`.
Firestore and Storage also have free tiers (50K reads + 20K writes/day,
1GB storage). Realistically, a small store costs **$0–5/month** until
traffic grows meaningfully. Set a budget alert to be safe:

```bash
gcloud billing budgets create \
  --billing-account=YOUR_BILLING_ACCOUNT_ID \
  --display-name="Online Store budget" \
  --budget-amount=20 \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.9 \
  --threshold-rule=percent=1.0
```
(Find `YOUR_BILLING_ACCOUNT_ID` via `gcloud billing accounts list`.)

---

## Troubleshooting

**"PERMISSION_DENIED" on any `gcloud` command** — your account lacks the
IAM role for that action. Check
https://console.cloud.google.com/iam-admin/iam, or ask the project owner.

**Cloud Run deploy succeeds but the site shows a 500 error** — check logs
(see "Monitoring" above). Most common cause: a typo in `--set-env-vars`
(e.g. wrong `FIREBASE_PROJECT_ID`), or the service account is missing an
IAM role from step 4.

**"Firebase credentials file not found" in logs, then metadata-server
warnings** — this is expected and harmless *if* you didn't set
`FIREBASE_CREDENTIALS_PATH`/`FIREBASE_CREDENTIALS_JSON` in the Cloud Run
env vars (correct — see step 7). It means the app fell through to
Application Default Credentials as intended. If Firestore calls then fail
with an actual permission error, double check step 4's IAM bindings.

**Firestore queries fail with "The query requires an index"** — the index
deploy (step 8) is still building, or was skipped. Check the Firestore
console's Indexes tab; wait for "Enabled" status.

**A category filter on the shop page shows "No items match that" even
though matching active products exist** — same root cause as above, just
silent: the app catches the failed query rather than crashing, so it looks
like an empty result instead of an error. Check Cloud Run's logs for a
Firestore index error, and confirm all 7 rows in `firestore.indexes.json`
deployed and show "Enabled" — a category-only browse and a
category+search combo each need their own index.

**Admin login fails with "This account is not authorized for admin
access"** — the Firebase Auth sign-in succeeded, but step 9 (granting
admin access) wasn't done for that user, or was done against a different
project than the one Cloud Run is pointed at. Re-check `FIREBASE_PROJECT_ID`
in both places match.

**Image uploads fail** — check the service account has
`roles/storage.objectAdmin` (step 4), and that Firebase Storage is actually
enabled for the project (Firebase Console → Storage → Get started, if you
haven't already).

---

## See also

- **[README.md](./README.md)** — project overview and local setup
- **[DOCUMENTATION.md](./DOCUMENTATION.md)** — running the store day to day once it's deployed
- **[CUSTOMIZATION.md](./CUSTOMIZATION.md)** — deploying a separate branded instance for a different customer
