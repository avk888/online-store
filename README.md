# Online Store

A general-purpose online store: FastAPI + Firestore backend, server-rendered
Jinja2/Bootstrap storefront, and an admin panel for managing products,
orders, and store branding. Cash on Delivery only — no payment processing.
Sell anything — clothing, electronics, home goods, whatever — the catalog
doesn't assume a product category.

## Documentation map

This repo has four docs, each for a different job — start with whichever
matches what you're trying to do:

| Doc | Read this when you want to... |
|---|---|
| **README.md** *(this file)* | Understand the project, run it locally (incl. Windows), and get a quick-reference for deploying to GCP |
| **[DEPLOYMENT.md](./DEPLOYMENT.md)** | Deploy to production on Google Cloud Run — full step-by-step with expected output, verification, troubleshooting, and cost expectations |
| **[DOCUMENTATION.md](./DOCUMENTATION.md)** | Run an *already-deployed* store day to day — add admins, change branding, add products, update stock, set up the order-confirmation webhook (e.g. WhatsApp follow-up), set contact/social details |
| **[CUSTOMIZATION.md](./CUSTOMIZATION.md)** | Reuse this codebase to set up a **separate, branded store for a different customer/client** — the onboarding checklist, what's a no-code change vs. a code change, and how customer data stays isolated |

All four ship inside this codebase — clone or copy the project and you have
everything needed to build, deploy, run, and customize it, without needing
anything from outside this repo.

## Stack

- **Backend:** FastAPI, Pydantic v2, Firebase Admin SDK (Firestore + Storage + Auth)
- **Frontend:** Jinja2 templates + Bootstrap 5 (custom design system on top), vanilla JS
- **Auth:** Firebase Authentication (admin panel only — customers don't have accounts)
- **Storage:** Firebase Storage, with server-side image optimization (Pillow)

## Requirements

- **Python 3.11 or newer** (developed and tested against 3.12). Get the
  latest stable release from https://www.python.org/downloads/ — Python
  publishes regular patch releases (e.g. 3.12.7, 3.12.8, …) with security
  and bug fixes for each minor version, so prefer the newest patch of
  whichever line you install, and avoid alpha/beta/rc pre-releases for
  anything other than experimentation.
- `pip` (bundled with Python)
- A Firebase project (this doubles as your GCP project — see below)
- Docker, if you want to build the container image locally (optional —
  Google Cloud Build can do this for you, see the deployment section)

The Docker image (`Dockerfile`) is pinned to `python:3.12-slim`, which is a
rolling tag — rebuilding with `docker build --pull` (or letting Cloud Build
do it fresh) always picks up the latest patch release of 3.12 automatically,
so the deployed container stays current without you tracking version numbers.

## Project layout

```
app/
  config.py              # env-driven settings
  main.py                # FastAPI app, routers, error handlers
  dependencies.py        # admin auth dependencies
  template_engine.py     # shared Jinja2Templates instance (exposes store_settings() + |currency)
  firebase/
    firebase_config.py   # Firestore/Storage/Auth init (service account JSON, or GCP Application Default Credentials)
  models/                # Pydantic schemas (Product, Order, Category, Admin, StoreSettings)
  services/               # Firestore-backed business logic, no HTTP concerns
  routes/
    products.py, orders.py, categories.py   # public JSON API  (/api/...)
    pages.py                                 # public storefront pages
    admin.py, admin_auth.py                  # admin JSON API  (/api/admin/...)
    admin_pages.py                           # admin panel pages
  templates/              # customer-facing Jinja2 templates
  templates/admin/        # admin panel Jinja2 templates
  static/css, static/js   # storefront + admin assets
scripts/
  create_admin.py         # grant admin-panel access to a Firebase user
  seed_data.py             # sample categories/products for local dev
firestore.indexes.json    # composite indexes, deployable via Firebase CLI
firestore.rules            # locks Firestore to server-only access
firebase.json               # ties the two files above together for `firebase deploy`
Dockerfile                  # production container image
README.md                    # this file — overview, local setup, deployment quick-reference
DEPLOYMENT.md                 # detailed GCP Cloud Run production deployment guide
DOCUMENTATION.md               # day-to-day store operations guide
CUSTOMIZATION.md                # guide for reusing this codebase for a new customer/client
```

## Product variants

Products aren't assumed to have any particular kind of option. Each product
may have:

- **No variant groups at all** — just price, stock, and quantity (e.g. a coffee mug)
- **One or more independent variant groups** — each a name and a list of
  values, set per-product in the admin product form: `"Size"` →
  `["S","M","L"]`, and separately `"Color"` → `["Red","Blue"]`, and
  separately `"Material"` → `["Cotton","Linen"]`, all on the same product.
  A customer picks one value from *each* group before adding to cart.

This intentionally still tracks stock at the **product** level, not per
combination of selected values — e.g. a shirt with Size and Color groups
and 20 units in stock has 20 total across every Size × Color combination
combined, not 20 of each combination. That covers "this product comes in
these options" simply; a true per-combination SKU matrix (independent
stock per Size+Color pair) would need a bigger data model change (a
`variants` subcollection with its own stock counts) — a reasonable future
extension if a store needs it.

## Store branding

Store name, tagline, homepage headline/subtext, footer text, contact info,
and currency symbol are **not hardcoded** — they live in a single Firestore
document (`settings/store`) editable from **Admin → Settings**. A fresh
install has sensible generic defaults ("Online Store", etc.) until an admin
sets them. Changes propagate to the live site within ~30 seconds (short
in-process cache, not instant, to avoid a Firestore read on every page load).

---

# Part 1 — Run it locally

## 1. Firebase project setup (do this once, applies to both local + production)

1. Create a project at https://console.firebase.google.com. (A Firebase
   project *is* a GCP project — you'll reuse this same project ID when you
   deploy to Cloud Run later.)
2. Enable **Firestore** (Native mode) and **Storage**.
3. Enable **Authentication** → Sign-in method → **Email/Password**.
4. Web app config (for the admin login page's client-side sign-in): Project
   Settings → General → Your apps → Add app → Web. Copy `apiKey` and
   `authDomain` — you'll put these in `.env`. These are public-safe values,
   not secrets.
5. **For local development only**, get a service account key: Project
   Settings → Service Accounts → Generate new private key → save it as
   `firebase/service-account.json` in the project root (already gitignored).
   You won't need this for the production deployment — see Part 2.

## 2a. Set up locally on Windows

1. **Install Python.** Download the latest stable Python 3.12.x (or newer)
   installer from https://www.python.org/downloads/windows/. During setup,
   check **"Add python.exe to PATH"**. Verify it worked in PowerShell:
   ```powershell
   python --version
   ```
   If that's not found, try `py --version` instead (the Windows launcher) —
   use `py` in place of `python` in the commands below if so.

2. **Unzip the project** and open PowerShell in that folder.

3. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```
   If PowerShell blocks the activation script with an execution-policy
   error, run PowerShell as Administrator once and do:
   ```powershell
   Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
   ```
   then retry `.venv\Scripts\activate`. (Or just use Command Prompt instead
   of PowerShell — `cmd`'s `.venv\Scripts\activate.bat` isn't affected by
   this policy.)

4. **Install dependencies:**
   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   Upgrading pip first avoids a stale-pip edge case where Pillow tries to
   compile from source instead of using its prebuilt Windows wheel.

5. **Configure environment variables:**
   ```powershell
   copy .env.example .env
   ```
   Open `.env` in Notepad and fill in `FIREBASE_PROJECT_ID`,
   `FIREBASE_STORAGE_BUCKET`, `FIREBASE_WEB_API_KEY`, and
   `FIREBASE_WEB_AUTH_DOMAIN` from step 1 above.

6. **Place your service account key** at `firebase\service-account.json`
   (matching `FIREBASE_CREDENTIALS_PATH` in `.env.example`).

7. **Run the app:**
   ```powershell
   uvicorn app.main:app --reload
   ```
   Storefront: http://localhost:8000 — Admin: http://localhost:8000/admin

   If Windows Firewall prompts you to allow Python network access, click
   **Allow** (needed for the local server to accept connections).

8. **Create your first admin** (see step 3 below) and **seed sample data**
   (optional, step 4).

### Windows troubleshooting

- **`'python' is not recognized...`** — Python wasn't added to PATH during
  install. Re-run the installer → Modify → check "Add to PATH", or use the
  full path to `python.exe`, or use `py` instead.
- **Port 8000 already in use** — find and stop whatever's using it:
  ```powershell
  netstat -ano | findstr :8000
  taskkill /PID <the_pid_from_above> /F
  ```
  or just run uvicorn on a different port: `uvicorn app.main:app --reload --port 8080`.
- **Pillow / grpcio fails to install** — almost always a stale pip trying to
  build from source. Run `python -m pip install --upgrade pip` and retry.
- **SSL certificate errors calling Firebase** — usually a corporate
  proxy/VPN intercepting HTTPS. Try on a plain network connection, or add
  your corporate CA cert to Python's trust store.

## 2b. Set up locally on macOS/Linux

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env   # fill in Firebase values
uvicorn app.main:app --reload
```

## 3. Create your first admin

The admin panel has no self-service signup by design. To grant access:

```bash
# 1. Create the Firebase Auth user (Firebase Console -> Authentication ->
#    Users -> Add user), or via the Admin SDK.
# 2. Add them to the admins allow-list:
python -m scripts.create_admin owner@yourstore.com --name "Store Owner"
```

They can then sign in at `/admin/login` with that email/password.

## 4. (Optional) Seed sample data

```bash
python -m scripts.seed_data
```

Adds a few sample categories and products (spanning a sized item, a
colored item, and a plain no-variant item) so the storefront isn't empty.

## 5. Set your store's branding

Sign in to `/admin/settings` and fill in your store name, tagline, homepage
copy, contact info, and currency symbol.

## 6. Run with Docker instead (optional, local)

```bash
docker build -t online-store .
docker run -p 8000:8000 --env-file .env -v ${PWD}/firebase:/app/firebase online-store
```

---

# Part 2 — Deploy to production on GCP (Cloud Run)

**For a much more detailed, step-by-step walkthrough** — every command
explained with expected output, verification checkpoints, a troubleshooting
section, and cost expectations — see **[DEPLOYMENT.md](./DEPLOYMENT.md)**.
The summary below is the quick-reference version for people who've done
this before.


Cloud Run is the recommended target: it's serverless (scales to zero, no
servers to patch), gets free HTTPS automatically, and the app's Dockerfile
is already set up for it. Since your Firebase project *is* a GCP project,
no separate cloud account is needed.

## Prerequisites

- The gcloud CLI installed (https://cloud.google.com/sdk/docs/install) and
  authenticated: `gcloud init` then `gcloud auth login`
- Billing enabled on the GCP project (Cloud Run has a generous free tier,
  but billing must be enabled to deploy)
- The Firebase CLI for deploying Firestore indexes/rules:
  `npm install -g firebase-tools`, then `firebase login`

Set your project as the active one for the rest of these commands:

```bash
gcloud config set project YOUR_PROJECT_ID
```

## 1. Enable the required APIs

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com
```

## 2. Create a dedicated service account for Cloud Run

This is the key production difference from local dev: instead of a
downloaded `service-account.json` key file, Cloud Run runs *as* a service
account, and the app's Firebase Admin SDK picks that up automatically via
Application Default Credentials — no key file, nothing to leak or rotate.

```bash
gcloud iam service-accounts create online-store-run \
  --display-name="Online Store (Cloud Run)"

# Firestore read/write
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/datastore.user"

# Storage (product image uploads)
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"

# Verifying/creating admin sessions via Firebase Auth
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/firebaseauth.admin"
```

## 3. Store the app's secret key in Secret Manager

`SECRET_KEY` is the one genuine secret in this app's config (the Firebase
web values are public-safe by design). Generate a strong one and store it:

```bash
python -c "import secrets; print(secrets.token_hex(32))" | gcloud secrets create online-store-secret-key --data-file=-

gcloud secrets add-iam-policy-binding online-store-secret-key \
  --member="serviceAccount:online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

## 4. Build the container image with Cloud Build

No local Docker install needed — this builds in the cloud:

```bash
gcloud artifacts repositories create online-store \
  --repository-format=docker \
  --location=us-central1

gcloud builds submit --tag us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest
```

(Swap `us-central1` for whichever region you prefer — keep it consistent
across every command below.)

## 5. Deploy to Cloud Run

```bash
gcloud run deploy online-store \
  --image=us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest \
  --region=us-central1 \
  --service-account=online-store-run@YOUR_PROJECT_ID.iam.gserviceaccount.com \
  --allow-unauthenticated \
  --min-instances=0 --max-instances=4 --memory=512Mi \
  --set-env-vars="APP_ENV=production,LOG_LEVEL=INFO,FIREBASE_PROJECT_ID=YOUR_PROJECT_ID,FIREBASE_STORAGE_BUCKET=YOUR_PROJECT_ID.appspot.com,FIREBASE_WEB_API_KEY=your-web-api-key,FIREBASE_WEB_AUTH_DOMAIN=YOUR_PROJECT_ID.firebaseapp.com" \
  --set-secrets="SECRET_KEY=online-store-secret-key:latest"
```

Notes:
- **No `FIREBASE_CREDENTIALS_JSON`/`FIREBASE_CREDENTIALS_PATH` is set** —
  intentionally. The attached service account handles auth (step 2).
- `APP_ENV=production` makes the admin session cookie `secure=True`
  (HTTPS-only), which Cloud Run's automatic HTTPS satisfies.
- `--allow-unauthenticated` makes the storefront publicly reachable — this
  is what you want for a public shop. Cloud Run's own IAM is separate from
  this app's admin login, so the admin panel is still protected by Firebase
  Auth even with this flag set.
- Adjust `--min-instances` upward (e.g. `1`) if you want to avoid cold-start
  latency on the first request after idle periods, at the cost of paying for
  an always-on instance.

Cloud Run prints a `*.run.app` URL when this finishes — that's your live
storefront.

## 6. Deploy Firestore indexes and security rules

```bash
firebase deploy --only firestore --project YOUR_PROJECT_ID
```

This applies `firestore.indexes.json` (the composite indexes the app's
queries need) and `firestore.rules` (which denies all direct client access
to Firestore, since this app only ever talks to Firestore server-side
through the Admin SDK).

## 7. Create your first admin against the production project

Point a local `.env` at the same `FIREBASE_PROJECT_ID` (with a local
service-account key, or run this from Cloud Shell which already has
appropriate credentials), then:

```bash
python -m scripts.create_admin owner@yourstore.com --name "Store Owner"
```

Sign in at `https://YOUR-SERVICE-URL/admin/login`.

## 8. Set your store's branding

Visit `https://YOUR-SERVICE-URL/admin/settings` and fill in the store name,
tagline, homepage copy, and contact info.

## 9. (Optional) Custom domain

```bash
gcloud run domain-mappings create \
  --service=online-store \
  --domain=shop.yourdomain.com \
  --region=us-central1
```

Follow the DNS records Cloud Run gives you; it provisions and renews the
SSL certificate automatically.

## Redeploying after code changes

```bash
gcloud builds submit --tag us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest
gcloud run deploy online-store --image=us-central1-docker.pkg.dev/YOUR_PROJECT_ID/online-store/app:latest --region=us-central1
```

Cloud Build always builds `FROM python:3.12-slim` fresh, so each redeploy
picks up the latest 3.12 patch release automatically — no manual Python
version bumps needed on your end.

---

---

## Running the store day to day

For everything you'll do after the initial setup — adding admins, changing
the store name/branding, adding products, updating stock, and setting up
the order-confirmation webhook (e.g. to trigger WhatsApp follow-up via
Zapier/Make/n8n) and contact details (WhatsApp/phone/email/Instagram) — see
**[DOCUMENTATION.md](./DOCUMENTATION.md)**.

## Design notes / extension points

- **Cart:** no customer accounts, so the cart lives in browser localStorage
  (`static/js/cart.js`) and is posted once to `POST /api/orders` at checkout.
- **Stock:** deducted atomically the moment an order is *placed* (checkout),
  not deferred to admin confirmation — this reserves inventory immediately
  so concurrent shoppers can't both "successfully" order the same last
  unit. If an order is later cancelled/rejected (from pending or from
  confirmed), its stock is restored. See `order_service.py` and the
  Pending Orders admin page (`/admin/orders/pending`), which is meant to
  keep that queue moving so reserved-but-undecided stock doesn't pile up.
- **Search:** Firestore has no full-text search; `product_service.list_products`
  does a prefix match against a lowercased `name_lower` field. For
  substring/fuzzy search at scale, plug in Algolia/Typesense/Elasticsearch.
- **Images:** every upload is re-encoded server-side (resized, stripped of
  EXIF, JPEG-compressed) before reaching Firebase Storage — see
  `services/storage_service.py`.
- **Soft delete:** deleting a product marks it `active = false` rather than
  removing the Firestore doc, so historical orders referencing it stay
  intact.
- **Variants:** each product may have zero or more independent variant
  groups (Size, Color, Material, ...) — see "Product variants" above.
  Stock is still tracked at the product level, not per combination; a full
  SKU matrix would need a bigger data model change (a `variants`
  subcollection with its own stock counts).
- **Credentials:** resolved in this priority order (see
  `app/firebase/firebase_config.py`): `FIREBASE_CREDENTIALS_JSON` env var →
  `FIREBASE_CREDENTIALS_PATH` file → GCP Application Default Credentials
  (used automatically on Cloud Run). Local dev typically uses the file;
  production typically uses ADC via the attached service account.
- **Order webhooks:** two events -- `order.placed` (fired right after
  checkout, while the order is pending) and `order.confirmed` (fired when
  an admin confirms it) -- optionally POST the order's details to an
  admin-configured URL (Admin → Settings → Integrations) as a background
  task, so a slow/failing webhook never blocks checkout or confirmation --
  see `app/services/webhook_service.py`. This is a generic integration
  point rather than a built-in WhatsApp/SMS integration, so it isn't tied
  to one specific vendor; point it at a Zapier/Make/n8n workflow or your
  own small service. The payload also includes a WhatsApp support link and
  an order-status URL (built from the `public_base_url` setting). Full
  payload shape and setup examples in `DOCUMENTATION.md`.
- **Contact details:** WhatsApp/phone/email/Instagram are admin-editable
  (part of the same `StoreSettings` document as branding) and surface on
  the public `/contact` page and site footer — any left blank simply don't
  render, no placeholders shown to customers.
