# Store Operations Guide

A how-to guide for running the store day to day: adding admins, changing
branding, managing products and stock, and wiring up the order-confirmation
webhook (e.g. for WhatsApp notifications). For installing/deploying the app
itself, see `README.md` (local setup) and `DEPLOYMENT.md` (GCP production).

Everything in this guide happens either in the **admin panel** (`/admin`,
sign in first at `/admin/login`) or via a one-time command-line script — no
code changes or redeploys needed for any of it.

---

## 1. Adding a new admin user

Only existing admins can be created this way — there's no self-service
signup, by design, so a stranger can't sign up and get into your store's
backend.

### Step 1 — Create (or locate) the person's Firebase Auth account

Go to [Firebase Console](https://console.firebase.google.com) → your
project → **Authentication** → **Users**.

- **If they don't have an account yet:** click **"Add user"**, enter their
  email and a temporary password. Tell them the password (or better: have
  them use "Forgot password" on `/admin/login` to set their own the first
  time they sign in).
- **If they already have one** (e.g. they're an existing customer or team
  member with a Firebase account): just note their email, no need to
  create anything.

### Step 2 — Grant them admin-panel access

This is the step that actually matters — having a Firebase account alone
does **not** get someone into the admin panel; they also need to be on the
`admins` allow-list, which this command manages:

```bash
python -m scripts.create_admin newadmin@example.com --name "Jane Doe"
```

Run this from the project root, with your `.env` pointed at the right
Firebase project (locally), or from Cloud Shell / anywhere with the right
credentials if managing a production store (see `DEPLOYMENT.md` step 9 for
the production version of this).

Expected output:
```
Granted admin access to newadmin@example.com (uid=...).
They can now sign in at /admin/login with their Firebase Auth password.
```

### Step 3 — They sign in

They can now go to `https://your-store-url/admin/login` and sign in with
their email + Firebase Auth password. They'll land on the same dashboard,
products, orders, and settings pages as any other admin — this app doesn't
currently have different permission tiers (every admin can do everything).

### Removing an admin

There's no CLI command for this yet — remove access by deleting their
document from the `admins` Firestore collection directly:
Firebase Console → Firestore Database → `admins` collection → find the
document with their `uid` → delete it. Their Firebase Auth account still
exists (they could still theoretically sign in elsewhere with it), but
they'll be rejected at the admin allow-list check with "This account is
not authorized for admin access."

---

## 2. Changing the store name (and other branding)

All of this lives on one page: **Admin → Settings** (`/admin/settings`).

1. Sign in at `/admin/login`
2. Click **Settings** in the sidebar
3. Edit any of:
   - **Store name** — shown in the navbar, footer, and browser tab title
   - **Tagline** — short line near the homepage headline
   - **Homepage headline / subtext** — the big hero text on `/`
   - **Footer "about" text** — the paragraph in the site footer
   - **Currency symbol** — used everywhere a price is shown
4. Click **Save settings**

Changes appear on the live storefront within about 30 seconds (there's a
short cache so the site isn't reading Firestore on every single page load
— see "Store branding" in `README.md` for why).

There's no need to touch any code or redeploy anything for this — it's all
stored in Firestore and read at request time.

---

## 3. Adding a new product

**Admin → Products → Add product** (`/admin/products/new`).

Fill in:

| Field | Notes |
|---|---|
| **Name** | Shown everywhere — product cards, detail page, cart, order summaries |
| **Category** | Free text — type a new one, or pick an existing one from the dropdown suggestions. Used for the Shop page's category filter |
| **Description** | Shown on the product detail page |
| **Price** | In your store's currency (set in Settings) |
| **Stock quantity** | See "Updating stock" below for what this number means over time |
| **Visible in storefront** | Uncheck to hide a product without deleting it (e.g. while you're still writing the description) |
| **Variants** *(optional, can add several)* | See below |
| **Images** | Drag and drop, or click to browse. Every image is automatically resized and compressed server-side — upload whatever you have, don't worry about pre-resizing |

### How categories work

There's no separate "manage categories" page — whatever you type into a
product's **Category** field automatically becomes a filter option on the
Shop page and appears in the datalist suggestions the next time you add a
product. That means **spelling and capitalization matter**: `"Books"` and
`"books"` (or `"Book"`) are treated as two different categories and will
show up as two separate filter chips. Use the suggestions dropdown when
editing/adding a product to reuse an existing category exactly rather than
retyping it, to keep your filter list clean.

There's also an optional **Subcategory** field, nested under Category —
e.g. Category `"Electronics"` with Subcategory `"Audio"` or
`"Cables & Chargers"`. It works the same way (free text, no separate
management page, autocomplete suggestions), and the Shop page only shows a
Subcategory filter once a visitor has already picked a Category — it's a
narrowing filter, not a standalone one. Leave it blank if a product doesn't
need it.

### Variants (optional, and you can combine several)

A product can have **zero, one, or several independent variant groups** —
e.g. a T-shirt can have both a **Size** group (S/M/L) *and*, separately, a
**Color** group (Black/White/Navy), and a customer has to pick one value
from each before adding it to cart.

To add a group: click **"+ Add variant group"**, type a group name (e.g.
"Size", "Color", "Material" — anything you want), then add each option
value one at a time (type a value, click **Add value**, repeat). Click
**"+ Add variant group"** again for a second independent group (up to 5
groups per product, 30 values per group).

If the product doesn't need any of this (e.g. a single-SKU item like a
coffee mug), just don't add any groups — no picker will show up on the
product page, customers just pick a quantity and add to cart.

**Important:** stock is tracked at the *product* level, not per
combination of selected values. If you list a shirt with Size S/M/L and
Color Black/White and set stock to 20, that's 20 total across every
size-and-color combination combined, not 20 of each combination. If you
need fully independent stock per combination (e.g. "Red is sold out but
Blue still has plenty"), list them as **separate products** instead (e.g.
"Shirt — Red" and "Shirt — Blue" as two products) until true per-variant
stock is built (see the "Variants" note in `README.md`'s extension points).

Click **Create product** when done. It's live on the storefront immediately.

### Removing a product — two steps, on purpose

There are two distinct actions, and they're kept separate deliberately so
a live product can never be permanently wiped out in one accidental click:

1. **Delete** (on an active product) — this is a *soft* delete: it marks
   the product inactive and hides it from the storefront immediately, but
   the record itself is kept. Past orders that included this product stay
   fully intact (they keep their own snapshot of the name and price, so
   they never depend on the product record still existing).
2. **Delete permanently** (only available once a product is already
   inactive) — this actually removes the product record from the
   database. Use this to clean up test/duplicate entries you don't need
   any history for. This cannot be undone.

So to fully remove a test product: click **Delete** first (if it's still
active), then find it again in the products list — it'll now show a
**Delete permanently** button in place of the regular Delete — and click
that.

---

## 4. Updating stock (adding or removing)

There's no separate "adjust stock by ±N" control — you edit the stock
number directly to whatever the new correct total is.

1. **Admin → Products**, find the product, click **Edit**
2. Change the **Stock quantity** field to the new total
   - Restocked 10 more units and had 5 left? Set it to `15`.
   - Sold some outside this system, or found damaged stock? Subtract that
     amount and set it to the new lower number.
3. Click **Save changes**

The product list also shows a **Low stock** badge (products at or below 5
units by default) on the dashboard, so you can spot what needs reordering
without checking every product individually.

### How stock decreases and recovers automatically

You don't need to manually adjust stock after every sale — most of the
time it's handled for you:

- **The moment a customer checks out**, stock is reserved (deducted)
  immediately — not when you later confirm the order. This is deliberate:
  it stops two shoppers from both "successfully" ordering the very last
  unit at the same time. A product's stock number on the storefront always
  reflects what's *actually* still available to order, in real time.
- **If you confirm the order**, nothing further happens to stock — it was
  already reserved at checkout.
- **If you reject/cancel an order** (whether it was still pending or
  already confirmed), that order's stock is **added back** automatically.

The one thing to be aware of: an order that's placed but never confirmed
*or* rejected keeps its stock reserved indefinitely — there's no automatic
expiry. That's exactly why there's a dedicated **Pending Orders** page (see
below) — make working through it promptly part of the normal routine
rather than letting orders sit.

---

## 5. Order confirmation → the Pending Orders queue → webhook → WhatsApp / payment follow-up

### The Pending Orders queue

**Admin → Pending Orders** (`/admin/orders/pending`) is a dedicated,
focused view for working through every order that's waiting on a decision
— each shown as a card with the customer's full delivery details and every
line item already visible (no clicking to expand), with **Confirm order**
and **Reject & restock** side by side.

This is separate from **Admin → All Orders**, which shows every order
across every status (pending/confirmed/cancelled) with a filter — useful
for looking something up, whereas Pending Orders is the page to work
through daily.

- **Confirm order** — marks it Confirmed. Stock was already reserved when
  the customer checked out, so nothing further happens to inventory. This
  is where you'd typically call the customer or message them to verify the
  delivery address and confirm payment (Cash on Delivery).
- **Reject & restock** — marks it Cancelled and **adds the reserved stock
  back** to that product automatically. Use this for orders you can't
  fulfill (out of the delivery area, customer unreachable, fraudulent, etc.).

Both actions are also available from the **All Orders** page.

### The webhook: what it's for

You can trigger further communication (WhatsApp, address confirmation,
payment options) at **two points** in an order's life — configured once,
fires automatically both times:

- **`order.placed`** — fires the instant a customer completes checkout
  (order still Pending). Useful for notifying *you* (the admin) immediately
  that a new order needs review — e.g. a Slack/WhatsApp ping to whoever's
  working the Pending Orders queue.
- **`order.confirmed`** — fires when you click Confirm. Useful for
  notifying the *customer* their order is confirmed and following up on
  delivery address / payment.

This app doesn't hardcode a WhatsApp integration directly — that would mean
baking in one specific vendor's credentials and API (Twilio, Meta's
WhatsApp Business Platform, etc.), which varies a lot depending on what
you actually sign up for. Instead, there's a generic **webhook** you point
at whatever automation tool or service you use, and *that* sends the
actual WhatsApp message — the same URL receives both events, and your
downstream automation branches on the `event` field.

**How it works:**

1. Go to **Admin → Settings → Integrations**
2. Enter a URL in **"Order confirmation webhook URL"**
3. (Recommended) Also set **"Public base URL"** in the same section to your
   live site's address (e.g. `https://shop.example.com`) — this lets the
   webhook payload include a working link to the order's status page
4. Save

From then on, both events above send an HTTP POST to that URL with the
order's full details as JSON, in the background — a slow or failing
webhook never blocks or breaks checkout or order confirmation.

### Payload sent to your webhook

```json
{
  "event": "order.confirmed",
  "order": {
    "id": "abc123",
    "status": "confirmed",
    "total_amount": 79.98,
    "customer": {
      "name": "Jane Doe",
      "phone": "+15551234567",
      "address": "123 Main St, Springfield"
    },
    "items": [
      {
        "product_id": "xyz789",
        "product_name": "Classic Cotton T-Shirt",
        "selected_variants": { "Size": "M", "Color": "Black" },
        "quantity": 2,
        "unit_price": 18.00
      }
    ],
    "created_at": "2026-08-07T10:15:00+00:00",
    "updated_at": "2026-08-07T10:20:00+00:00"
  },
  "store": {
    "whatsapp_support_url": "https://wa.me/15551234567",
    "order_confirmation_url": "https://shop.example.com/order-success?order_id=abc123"
  }
}
```

`event` is `"order.placed"` or `"order.confirmed"` depending on which
happened. `store.whatsapp_support_url` comes from your WhatsApp number in
Settings (empty string if not set); `store.order_confirmation_url` comes
from combining **Public base URL** with the order's own status page (empty
string if Public base URL isn't set). `items[].selected_variants` is an
object mapping each variant group name to the customer's chosen value for
that product (empty object `{}` for a product with no variants).

### What to point the webhook at

You need something on the other end that receives this POST and actually
sends the WhatsApp message. A few common options, roughly easiest to most
flexible:

- **[Make.com](https://make.com) or [Zapier](https://zapier.com)** — both
  have a "Webhook" trigger and a WhatsApp action (via their WhatsApp
  Business integration, or via Twilio). No code required: create a
  scenario/zap, copy the webhook URL it gives you into Admin → Settings,
  branch on `event` (`order.placed` → notify you; `order.confirmed` →
  notify the customer), map the JSON fields into a WhatsApp message
  template.
- **[n8n](https://n8n.io)** (self-hosted or cloud) — same idea, more
  control, still no-code/low-code.
- **A small custom service** — if you have a WhatsApp Business API
  provider (Twilio, 360dialog, Meta directly), write a small endpoint
  (even a single Cloud Function) that receives this payload and calls
  their send-message API with `order.customer.phone` and a templated
  message about delivery/payment confirmation. This is the most flexible
  option since you control the message content and any follow-up logic
  (e.g. sending a payment link).

A typical `order.confirmed` message template built from this payload:
> Hi {{order.customer.name}}, your order #{{order.id}} for
> {{currency}}{{order.total_amount}} is confirmed! We'll deliver to
> {{order.customer.address}} — reply here to confirm this address is
> correct, and let us know if you'd like to pay by cash or card on
> delivery. Track it here: {{store.order_confirmation_url}}

### Testing the webhook

A free tool like [webhook.site](https://webhook.site) gives you a
throwaway URL that shows every request it receives — paste that into
Admin → Settings temporarily, place a test order (checks `order.placed`)
and confirm it (checks `order.confirmed`), and check both payloads arrive
looking like the example above before pointing it at your real automation.

### If the webhook fails

Failures are logged server-side (see `DEPLOYMENT.md`'s "Monitoring and
logs" section for how to view them) but never surfaced as an error to the
customer or admin — checkout and order confirmation always succeed
independently of whether the webhook delivered. It's a genuinely parallel,
best-effort process: if notifying the webhook about a new order fails for
any reason, the order itself is completely unaffected, it just won't have
triggered whatever automation you'd set up. If WhatsApp messages seem to
have stopped going out, check the logs for `Order webhook delivery failed`
or a non-2xx response logged against the order ID.

---

## 6. Contact Us / company details (WhatsApp, phone, email, Instagram)

All customer-facing contact details live in **Admin → Settings → Contact &
social**, and automatically appear on:

- The public **Contact Us** page (`/contact`, linked in the navbar and footer)
- The site footer (WhatsApp/email/phone/Instagram links, whichever are filled in)

| Field | Format | Where it shows up |
|---|---|---|
| **Contact email** | Any valid email | Footer, Contact page (as a `mailto:` link) |
| **Contact phone** | Any format you like (shown as typed) | Footer, Contact page (as a `tel:` link) |
| **WhatsApp number** | **Digits only, with country code, no `+` or spaces** — e.g. `15551234567` for a US number `+1 (555) 123-4567` | Footer, Contact page, built into a `wa.me` link customers can click to start a chat directly |
| **Instagram URL** | Full URL, e.g. `https://instagram.com/yourstore` | Footer, Contact page |

**Any field left blank simply doesn't show up** — there's no placeholder
or broken link shown to customers for a channel you haven't set up yet. If
none of the four are filled in, the Contact page shows a plain "coming
soon" message instead of an empty page.

This is the same place where you'd also set the order-confirmation webhook
(see section 5) — it's grouped under "Integrations" right below "Contact &
social" on the same Settings page, since both are about how the store
communicates with customers.

---

## Quick reference

| I want to... | Where |
|---|---|
| Add a new admin | `python -m scripts.create_admin <email>` |
| Remove an admin | Delete their doc from Firestore's `admins` collection |
| Change store name / tagline / homepage copy | Admin → Settings |
| Set WhatsApp / email / phone / Instagram | Admin → Settings → Contact & social |
| Trigger WhatsApp/payment follow-up on new + confirmed orders | Admin → Settings → Integrations → Order confirmation webhook URL + Public base URL |
| Add a product | Admin → Products → Add product |
| Give a product multiple options (Size + Color + Material, etc.) | Product form → "+ Add variant group" (repeat per group) |
| Hide a product without deleting it | Edit product → uncheck "Visible in storefront" |
| Remove a product entirely (test data, duplicates) | Delete it first (deactivates), then Delete permanently on the now-inactive product |
| Filter products by category and a nested subcategory | Product form → Category + optional Subcategory fields |
| Update stock | Edit product → change Stock quantity to the new total |
| See which products are running low | Admin dashboard → Low stock section |
| Work through orders needing a decision | Admin → Pending Orders |
| Confirm / reject an order | Admin → Pending Orders (or All Orders) |

---

## See also

- **[README.md](./README.md)** — project overview and local setup
- **[DEPLOYMENT.md](./DEPLOYMENT.md)** — deploying this store to production on GCP
- **[CUSTOMIZATION.md](./CUSTOMIZATION.md)** — reusing this codebase for a different customer/client
