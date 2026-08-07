# Reusing This Codebase for a New Customer

This guide is for a different situation than `DOCUMENTATION.md` (which
covers running *one already-deployed* store day to day). Read this one if
you're taking this codebase and setting up a **new, separate, branded
store for a different customer/client** — e.g. you're an agency or
developer deploying this for multiple businesses.

## How isolation works here

**There is no built-in multi-tenancy** — one deployment (one Cloud Run
service + one Firebase project) serves exactly one store. That's a
deliberate simplicity trade-off, and it has a real upside: **each
customer's data is fully isolated** — their products, orders, customer
phone numbers/addresses, and admin accounts live in a completely separate
Firestore database with no shared infrastructure, so there's no risk of
one customer's data ever leaking into another's queries, and each customer
can be billed/scaled/deleted independently.

The trade-off is operational: onboarding customer #10 means repeating the
setup process, not just adding a row to a table. This guide is that
repeatable process.

*(If you outgrow this and want one deployment serving many stores from a
single codebase, that's a bigger architectural change — a `store_id` field
threaded through every Firestore query and Storage path, plus per-tenant
subdomain routing. Worth knowing this is possible later; not necessary to
build until you actually have that scaling problem.)*

## Two levels of customization

| Level | What it covers | How | Needs a redeploy? |
|---|---|---|---|
| **Content** | Store name, tagline, homepage copy, contact info, currency, WhatsApp/Instagram, products, images | Admin panel (`/admin/settings`, `/admin/products`) | No — takes effect live |
| **Design** | Color palette, fonts, layout, logo | Edit `app/static/css/style.css` design tokens, `app/templates/base.html` | Yes |

Most customers only need **Content**-level customization — a different
name, different products, different colors of contact info, but the same
visual design. Only reach for **Design**-level changes if a customer
specifically wants a different look (different accent color, different
typography) than the boutique-editorial style this ships with.

---

## Onboarding a new customer, step by step

### 1. Get a clean copy of the codebase

```bash
cp -r online-store online-store-customername
cd online-store-customername
```
Or, if you're tracking this in git, a fresh `git clone` per customer (or a
branch per customer, if you want to track customer-specific code-level
tweaks separately from the shared base).

### 2. Create a dedicated Firebase project for this customer

Don't reuse a Firebase project across customers — this is what gives you
data isolation. Follow README.md's "Firebase project setup" section fresh:
new project at https://console.firebase.google.com, enable Firestore,
Storage, and Email/Password auth, get the web config values.

Name the project something identifiable, e.g. `acme-store-prod`, so it's
unambiguous in the Firebase/GCP console later when you have several.

### 3. Content customization (no code changes)

Follow local setup (README.md Part 1) or go straight to production
(DEPLOYMENT.md) pointed at the new Firebase project, then:

1. Create the customer's first admin account (`scripts/create_admin.py`,
   or hand them their own login and have them self-serve from there if
   you've created their Firebase Auth user for them)
2. Sign in to `/admin/settings` and set:
   - Store name, tagline, homepage headline/subtext, footer text
   - Contact email, phone, WhatsApp number, Instagram URL
   - Currency symbol
   - Order confirmation webhook URL, if they want WhatsApp/automation
     follow-up (see DOCUMENTATION.md section 5)
3. Add their real products at `/admin/products/new`, or if they've given
   you a spreadsheet of products, consider adapting `scripts/seed_data.py`
   as a one-off import script (it's already a working example of calling
   `product_service.create_product` programmatically)

**This alone is enough for most customers** — a fully rebranded, working
store with their products, no code touched.

### 4. Design customization (optional, needs a code change + redeploy)

Only do this if the customer wants a different visual identity than the
default. The design tokens are centralized, so most changes are a handful
of CSS variable edits rather than hunting through every template.

**Colors** — edit the `:root` block at the top of
`app/static/css/style.css`:
```css
:root {
  --color-bg: #faf7f4;        /* page background */
  --color-ink: #221f26;       /* main text color */
  --color-accent: #7b2d42;    /* primary buttons, links, active states */
  --color-accent-hover: #5e2233;
  --color-accent-soft: #c98ca0;
  --color-gold: #b8925a;      /* price text, low-stock badge */
  --color-sage: #6f7d63;      /* success/confirmed status */
  --color-line: #e4ddd6;      /* borders, dividers */
}
```
Change these to the customer's brand colors and every button, price, badge,
and status pill across the whole site (storefront *and* admin panel)
updates consistently — nothing else needs touching.

**Fonts** — also in `style.css`, near the top:
```css
--font-display: "Fraunces", "Georgia", serif;  /* headlines, prices */
--font-body: "Inter", -apple-system, BlinkMacSystemFont, sans-serif;  /* everything else */
```
Swap in different Google Fonts — remember to also update the `<link>` tag
pulling the font from Google Fonts in `app/templates/base.html` and
`app/templates/admin/base.html` (search for `fonts.googleapis.com`) to
match.

**Logo** — this app currently renders the store name as styled text (no
image logo slot). To add one: put the logo file in `app/static/img/`, and
replace the `<a href="/" class="brand">{{ store.store_name }}</a>` line in
`app/templates/base.html` with an `<img>` tag pointing at it. (This is a
code change, not an admin-panel setting — logos aren't currently part of
`StoreSettings`.)

After any design change, redeploy (see DEPLOYMENT.md's "Redeploying after
code changes").

### 5. Deploy this customer's instance

Follow DEPLOYMENT.md fully, using this customer's Firebase project ID
throughout. Use a distinguishable Cloud Run service name if you're managing
several customers in the same GCP org, e.g. `--service=acme-store` instead
of the generic `online-store`.

### 6. Custom domain (usually expected for a real customer)

DEPLOYMENT.md step 12 — map the customer's own domain
(`shop.acmecompany.com`) to their Cloud Run service.

### 7. Hand off

Give the customer:
- Their admin login URL (`https://their-domain/admin/login`) and credentials
- A pointer to `DOCUMENTATION.md` (or a trimmed version of it) so they can
  self-serve day-to-day tasks — adding products, updating stock, changing
  branding — without needing you for every small change

---

## Keeping customers in sync with codebase updates

If you fix a bug or add a feature to the shared codebase later, you'll want
to roll it out to every customer's deployment. Two common approaches:

- **Manual**: repeat DEPLOYMENT.md's "Redeploying after code changes" for
  each customer's Cloud Run service, pointed at their own Firebase project
  env vars each time.
- **Scripted**: write a small script that loops over a list of
  `(project_id, region, service_name)` tuples and runs the
  `gcloud builds submit` / `gcloud run deploy` pair for each — worth doing
  once you have more than a handful of customers, not necessary for just
  one or two.

Either way, **customer-specific content lives entirely in each customer's
Firestore** (branding, products, orders, admins) — redeploying the shared
code never touches or resets any of that.

## Quick checklist for onboarding customer #N

- [ ] New Firebase project created, Firestore/Storage/Auth enabled
- [ ] `.env` (local) or Cloud Run env vars (production) point at the new project
- [ ] First admin account created and can sign in
- [ ] Store branding set in `/admin/settings`
- [ ] Contact details (WhatsApp/phone/email/Instagram) set
- [ ] Products added
- [ ] Firestore indexes + rules deployed (`firebase deploy --only firestore`)
- [ ] (If needed) Design tokens customized and redeployed
- [ ] Custom domain mapped
- [ ] Customer handed login credentials + `DOCUMENTATION.md`
