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
| **Variant** *(optional)* | See below |
| **Images** | Drag and drop, or click to browse. Every image is automatically resized and compressed server-side — upload whatever you have, don't worry about pre-resizing |

### Variants (optional)

If the product comes in different options — sizes, colors, whatever — give
the variant a **name** (e.g. "Size" or "Color") and add each **option
value** one at a time (type a value, click Add, repeat). Customers will see
a "Select {name}" picker on the product page.

If the product doesn't need this (e.g. a single-SKU item like a coffee
mug), just leave the variant name blank — no picker will show up, customers
just pick a quantity and add to cart.

**Important:** stock is tracked at the *product* level, not per variant
value. If you list a shirt with sizes S/M/L and set stock to 20, that's 20
total across all sizes combined, not 20 of each. If you need independent
stock per size/color, list them as **separate products** instead (e.g.
"Blue Shirt" and "Red Shirt" as two products) until per-variant stock is
built (see the "Variants" note in `README.md`'s extension points).

Click **Create product** when done. It's live on the storefront immediately.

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

**Note on how stock actually decreases automatically:** you don't need to
manually decrement stock after every sale — that happens on its own, but
only at a specific moment: when you **confirm** an order (see the next
section), not when the order is placed. An order sitting as "Pending" does
not yet reduce stock. This is intentional — see "Stock" in `README.md`'s
design notes for why.

---

## 5. Order confirmation → webhook → WhatsApp / payment follow-up

### How order status works

Every order starts as **Pending** when a customer checks out. An admin then
does one of two things from **Admin → Orders**:

- **Confirm** — atomically deducts stock for every item in the order, and
  marks it Confirmed. This is where you'd typically call the customer or
  message them to confirm delivery address and discuss payment (Cash on
  Delivery).
- **Cancel** — marks it Cancelled. Stock is never touched for a cancelled
  order (nothing was deducted while it was Pending).

### The webhook: what it's for

You asked specifically about triggering further communication (WhatsApp,
address confirmation, payment options) **after** an order is confirmed.
This app doesn't hardcode a WhatsApp integration directly — that would mean
baking in one specific vendor's credentials and API (Twilio, Meta's
WhatsApp Business Platform, etc.), which varies a lot depending on what
you actually sign up for. Instead, there's a generic **webhook** you point
at whatever automation tool or service you use, and *that* sends the
actual WhatsApp message.

**How it works:**

1. Go to **Admin → Settings → Integrations**
2. Enter a URL in **"Order confirmation webhook URL"**
3. Save

From then on, every time an admin clicks **Confirm** on an order, the app
sends an HTTP POST to that URL with the order's full details as JSON. This
happens in the background — a slow or failing webhook never blocks or
breaks the order confirmation itself.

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
        "variant": "M",
        "quantity": 2,
        "unit_price": 18.00
      }
    ],
    "created_at": "2026-08-07T10:15:00+00:00",
    "updated_at": "2026-08-07T10:20:00+00:00"
  }
}
```

### What to point the webhook at

You need something on the other end that receives this POST and actually
sends the WhatsApp message. A few common options, roughly easiest to most
flexible:

- **[Make.com](https://make.com) or [Zapier](https://zapier.com)** — both
  have a "Webhook" trigger and a WhatsApp action (via their WhatsApp
  Business integration, or via Twilio). No code required: create a
  scenario/zap, copy the webhook URL it gives you into Admin → Settings,
  map the JSON fields (`order.customer.phone`, `order.customer.address`,
  `order.total_amount`, etc.) into a WhatsApp message template.
- **[n8n](https://n8n.io)** (self-hosted or cloud) — same idea, more
  control, still no-code/low-code.
- **A small custom service** — if you have a WhatsApp Business API
  provider (Twilio, 360dialog, Meta directly), write a small endpoint
  (even a single Cloud Function) that receives this payload and calls
  their send-message API with `order.customer.phone` and a templated
  message about delivery/payment confirmation. This is the most flexible
  option since you control the message content and any follow-up logic
  (e.g. sending a payment link).

A typical message template built from this payload:
> Hi {{order.customer.name}}, your order #{{order.id}} for
> {{currency}}{{order.total_amount}} is confirmed! We'll deliver to
> {{order.customer.address}} — reply here to confirm this address is
> correct, and let us know if you'd like to pay by cash or card on
> delivery.

### Testing the webhook

A free tool like [webhook.site](https://webhook.site) gives you a
throwaway URL that shows every request it receives — paste that into
Admin → Settings temporarily, confirm an order, and check the payload
arrives looking like the example above before pointing it at your real
automation.

### If the webhook fails

Failures are logged server-side (see `DEPLOYMENT.md`'s "Monitoring and
logs" section for how to view them) but never surfaced to the admin as an
error — the order confirmation itself always succeeds independently of
whether the webhook delivered. If WhatsApp messages seem to have stopped
going out, check the logs for `Order webhook delivery failed` or a
non-2xx response logged against the order ID.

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
| Trigger WhatsApp/payment follow-up after confirming an order | Admin → Settings → Integrations → Order confirmation webhook URL |
| Add a product | Admin → Products → Add product |
| Hide a product without deleting it | Edit product → uncheck "Visible in storefront" |
| Update stock | Edit product → change Stock quantity to the new total |
| See which products are running low | Admin dashboard → Low stock section |
| Confirm / cancel an order | Admin → Orders |

---

## See also

- **[README.md](./README.md)** — project overview and local setup
- **[DEPLOYMENT.md](./DEPLOYMENT.md)** — deploying this store to production on GCP
- **[CUSTOMIZATION.md](./CUSTOMIZATION.md)** — reusing this codebase for a different customer/client
