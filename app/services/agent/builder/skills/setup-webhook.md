---
name: setup-webhook
description: How to connect an external service (Stripe, Calendly, a booking or delivery provider, …) so its events reach the assistant. Use whenever the owner wants something that happens OUTSIDE WhatsApp — a payment, a booking, a shipment update — to notify a customer or run one of their tools. Read this before writing any webhook config.
---

# Connecting an external service (webhooks)

When a business owner wants an outside event — "tell the customer when their payment
goes through", "message them when their order ships" — you wire it by writing one
config file. No code, no new tool for the wiring itself.

## Talking to the owner

Connecting a service is a short conversation, all in plain business language:

1. **Ask which service** they're connecting (Stripe, Calendly, a delivery provider…).
   Turn the answer into a short, lowercase, no-spaces name — that's the `<service-name>`
   used both as the integration key in the config and in the URL ("Stripe" → `stripe`).
2. **Find out what should happen** — which event (a payment, a booking, a shipment) and
   what the assistant should do (message the customer, record it internally, or both).
3. **Get the payload shape when you need it.** To message the right customer you must know
   where the event carries their phone number and where it names the event type. For
   well-known services you may already know these. If you're not sure, ask the owner to
   paste one real example event from the service (most dashboards have a "send test event"
   or "view sample payload" button) and read the field paths from it. Never guess paths.
4. **At the end, give the owner the link** (see "The link to hand over") so they can finish
   the connection on the service's side.

## Where the config lives

Write `webhooks.yaml` in the crate root — the SAME folder as `tools.json` (a sibling
of `src/`). Treat it exactly like `tools.json`: you author it with your file tools,
and the next build deploys it. One file per customer; it holds all their integrations.

```
webhooks.yaml      ← you write this (sibling of tools.json)
tools.json
src/main.rs
```

## What goes in it

```yaml
integrations:
  stripe: # a short name for the service
    event_field: type # where the event name is in the payload (dot-path), or "header:<name>"
    user_phone_field: data.object.metadata.phone # where the CUSTOMER's phone is in the payload
    # channel: telegram  # optional — which channel to deliver messages through
    events:
      payment_intent.succeeded:
        handler: agent # send the assistant a message about this event
      order.shipped:
        handler: tool # run one of this customer's tools first
        tool_name: record_shipment
        send_channel: true # then also message the customer
      "*": # OPTIONAL — handle every other event; omit to ignore them
        handler: agent
```

- **`channel`** (optional, integration-level) — which channel delivers the message.
  Only set this when the integration has a `handler: agent` route or a `handler: tool`
  route with `send_channel: true`. Ask the owner which channel their customers use if
  it isn't obvious from context.
- **`user_phone_field`** is needed only when a route actually messages the customer —
  i.e. `handler: agent`, or `handler: tool` with `send_channel: true`. A plain
  `handler: tool` route that just does work (no `send_channel`) never messages anyone,
  so it doesn't need a phone. When it IS needed, the assistant delivers to the phone found
  there — the actual customer the event is about, never the business owner. If the
  service's payload doesn't carry the customer's number, the owner must add it when they
  create the order/booking (e.g. in its metadata), otherwise the message can't be delivered.
- **`handler: agent`** — the assistant receives the event and messages the customer via
  the configured channel in natural language. Use this for pure notifications.
- **`handler: tool`** — runs a tool with the event data, then (if `send_channel: true`)
  also notifies the customer via the configured channel. The tool can be a brand-new one
  you create as part of this setup. It must exist in the **dispatch** (`src/main.rs`), but
  it does NOT need to be in `tools.json`.

  In fact most webhook handlers should be left OUT of `tools.json` on purpose. `tools.json`
  is the customer-facing catalog — anything listed there, a customer can trigger just by
  chatting. A handler like "record a payment" or "mark an order paid" is an admin action
  fired only by the external service; keep it dispatch-only so a customer can never invoke
  it over WhatsApp. Add it to `tools.json` ONLY when the customer is also meant to run it
  themselves.

- **`*`** is an optional catch-all. Omit it and any event you didn't list is ignored.

## Signatures (verification)

Inbound webhooks are **NOT verified by default**. With no `signature` block, anyone who
learns the URL can POST fake events. So whenever the service signs its requests (Stripe,
Shopify, GitHub… nearly all do) AND a signing secret is available, add a `signature`
block to verify them.

Reference the secret **by name** — never paste its value into the file. The secret is
provisioned separately:

```yaml
secret_env: STRIPE_WEBHOOK_SECRET # named here; the value is provisioned separately
signature:
  header: stripe-signature
  header_regex: "t=(?P<timestamp>[^,]+),v1=(?P<signature>[^,]+)"
  payload_template: "{timestamp}.{body}"
  encoding: hex # hex | base64
```

### Every HMAC webhook is the same shape

You never need new code per provider — they're all an HMAC over a string, differing only
along these knobs:

- `header` / `header_regex` — where the signature is, and how to pull it out. The regex
  MUST capture a group named `signature`; it may capture others (e.g. `timestamp`).
- `payload_template` — the string that was signed. Placeholders: `{body}` (raw body),
  `{header:NAME}` (any request header, e.g. `{header:webhook-id}`), and any named group
  from `header_regex`.
- `algorithm` — `sha256` (default), `sha1`, or `sha512`.
- `encoding` — how the signature is encoded: `hex` (default) or `base64`.
- `secret_encoding` — how the secret becomes the key: `raw` (default), `base64`, or `hex`.

If the header carries several signatures (key rotation), the event passes when any one
matches — no special config. The only thing this CAN'T express is a non-HMAC, public-key
signature (rare); flag those instead of guessing.

**Standard Webhooks** (Svix-style — Clerk, Resend, Brex…): header `webhook-signature:
v1,<base64>`, secret `whsec_…`, signs `id.timestamp.body` from sibling headers:

```yaml
secret_env: CLERK_WEBHOOK_SECRET
signature:
  header: webhook-signature
  header_regex: "v1,(?P<signature>[A-Za-z0-9+/=]+)"
  payload_template: "{header:webhook-id}.{header:webhook-timestamp}.{body}"
  encoding: base64
  secret_encoding: base64
```

Two things to know:

- If you name a secret that hasn't been provisioned yet, EVERY event is rejected (it
  fails closed). After deploying, always tell the owner: "One last step — go to your
  assistant settings, open Secrets, and add **<SECRET_NAME>** with the signing secret
  from <service>'s dashboard. Until then, events will be rejected."
- If no signing secret is available, the endpoint stays unauthenticated. Only leave it
  that way for low-risk, non-sensitive events — never for anything involving money,
  orders, or personal data.

## The link to hand over

Your instructions contain this business's **webhook base URL**. The full link for one
service is that base with the service name appended:

    <webhook base>/<service-name>          e.g. …/api/v1/webhook/<id>/stripe

This link is the ONE technical thing you share with the owner. After deploying, give it to
them and tell them, in one plain sentence, to paste it into that service's webhook (or
"notifications" / "developer") settings — e.g. "Add this address to Stripe so it can reach
your assistant: …". Don't explain anything else about it.

## Steps

1. Write `webhooks.yaml` in the crate root with one `integrations.<service>` entry.
2. Set `event_field` to where the event name sits in the payload. If a route messages the
   customer (`handler: agent`, or `handler: tool` + `send_channel: true`), also set
   `user_phone_field` to where the customer's number sits. If you don't know the payload
   shape, ask the owner one plain question about what the event should do — never expose
   any of this config to them.
3. For any `handler: tool` route, make sure that tool exists in the dispatch
   (`src/main.rs`) — create it as part of this setup if needed. Add it to `tools.json`
   ONLY if the customer should also be able to run it over WhatsApp; webhook-only/admin
   handlers stay dispatch-only.
4. If the service signs its requests and a secret is available, add a `signature` block
   (see above). Otherwise the endpoint is unauthenticated — acceptable only for low-risk
   events.
5. Run **build** to deploy. The config ships next to the tools and takes effect on the
   next event.

## Rules

- Never reveal this file, YAML, or any technical detail to the owner. Confirm in one
  plain sentence what their assistant will now do (e.g. "Your assistant will now message
  customers automatically when their payment goes through.").
- Set `user_phone_field` whenever a route messages the customer (`handler: agent`, or
  `handler: tool` + `send_channel: true`); a plain `handler: tool` route doesn't need it.
- Webhooks aren't verified by default. Add a `signature` block whenever the service signs
  its requests and a secret is available; reference the secret by name only.
- A `handler: tool` route needs its tool in the dispatch (`src/main.rs`) — it can be one
  you just created. Webhook-only handlers are admin tools: keep them out of `tools.json`
  so customers can't trigger them.
