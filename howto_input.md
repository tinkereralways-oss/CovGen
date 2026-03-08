# How to Structure Seed Input for CovGen

CovGen reads your seed JSON files and uses the **folder structure** to determine where the data gets sent (which API endpoint, Kafka topic, or MQ queue). This guide explains exactly how to name and organize your files.

## The Golden Rule

```
seeds/{transport}/{resource-or-topic}/{operation}/{file}.json
```

The folder path IS the metadata. CovGen does not read config inside the JSON to figure out the target — it reads the folder names.

## Transport Types

The **first folder** under your seeds directory is the transport type. Currently supported:

| Transport Folder | What It Means | Java Annotations CovGen Looks For |
|-----------------|---------------|-----------------------------------|
| `rest/` | REST API (HTTP) | `@GetMapping`, `@PostMapping`, `@PutMapping`, `@DeleteMapping`, `@PatchMapping`, `@RequestMapping` |
| `kafka/` | Kafka messaging | `@KafkaListener(topics = "...")` |

Any other transport name (e.g., `mq/`, `grpc/`, `graphql/`) is treated as REST-style (4-level structure required). To support them properly, add explicit class mappings in `covgen.yaml`.

---

## REST API Seeds

### Folder Structure (4 levels required)

```
seeds/rest/{resource}/{operation}/{file}.json
```

| Level | What It Is | Example |
|-------|-----------|---------|
| 1 | Transport | `rest` |
| 2 | Resource name (maps to URL path) | `orders` → `/orders` |
| 3 | Operation (determines HTTP method) | `create-order` → `POST` |
| 4 | JSON file (any descriptive name) | `happy-path.json` |

### How Operations Map to HTTP Methods

The **first word** before the first hyphen in the operation folder determines the HTTP method:

| Operation Prefix | HTTP Method | Example Operation Folder |
|-----------------|-------------|------------------------|
| `create-` | POST | `create-order`, `create-user` |
| `add-` | POST | `add-item`, `add-comment` |
| `get-` | GET | `get-order`, `get-details` |
| `list-` | GET | `list-orders`, `list-all` |
| `find-` | GET | `find-order`, `find-by-id` |
| `search-` | GET | `search-results`, `search-products` |
| `update-` | PUT | `update-order`, `update-profile` |
| `edit-` | PUT | `edit-settings`, `edit-name` |
| `modify-` | PUT | `modify-config`, `modify-address` |
| `delete-` | DELETE | `delete-order`, `delete-account` |
| `remove-` | DELETE | `remove-item`, `remove-member` |
| `patch-` | PATCH | `patch-status`, `patch-field` |
| *(anything else)* | POST (fallback) | `process-payment`, `submit-form` |

### REST Examples

```
seeds/
└── rest/
    ├── orders/
    │   ├── create-order/             # → POST /orders
    │   │   ├── happy-path.json       # Normal order
    │   │   ├── bulk-order.json        # Large order with many items
    │   │   └── minimal.json           # Minimum required fields
    │   ├── get-order/                 # → GET /orders
    │   │   ├── by-id.json
    │   │   └── not-found.json
    │   ├── update-order/              # → PUT /orders
    │   │   └── change-address.json
    │   └── delete-order/              # → DELETE /orders
    │       └── cancel.json
    ├── payments/
    │   ├── create-payment/            # → POST /payments
    │   │   ├── visa.json
    │   │   ├── mastercard.json
    │   │   └── bank-transfer.json
    │   └── get-payment/               # → GET /payments
    │       └── lookup.json
    └── users/
        ├── create-user/               # → POST /users
        │   └── signup.json
        ├── search-users/              # → GET /users
        │   └── by-email.json
        └── patch-user/                # → PATCH /users
            └── update-name.json
```

### What Goes Inside the JSON File

The JSON should be the **request body** (for POST/PUT/PATCH) or **query/path parameters** (for GET/DELETE). Whatever your test framework sends to the endpoint.

```json
// seeds/rest/orders/create-order/happy-path.json
{
  "customerId": "CUST-123",
  "items": [
    { "productId": "PROD-A", "quantity": 2, "price": 29.99 }
  ],
  "shippingAddress": {
    "street": "123 Main St",
    "city": "Springfield",
    "state": "IL",
    "zip": "62704"
  }
}
```

```json
// seeds/rest/orders/get-order/by-id.json
{
  "orderId": "ORD-001"
}
```

---

## Kafka Seeds

### Folder Structure (3 levels required)

```
seeds/kafka/{topic-name}/{file}.json
```

| Level | What It Is | Example |
|-------|-----------|---------|
| 1 | Transport | `kafka` |
| 2 | Topic name (exact Kafka topic) | `order-placed` |
| 3 | JSON file (any descriptive name) | `standard-event.json` |

Note: Kafka seeds have **no operation folder** — the topic name is enough. There is no HTTP method to derive.

### Kafka Examples

```
seeds/
└── kafka/
    ├── order-placed/                  # → topic: order-placed
    │   ├── standard-event.json
    │   ├── high-priority.json
    │   └── international.json
    ├── payment-processed/             # → topic: payment-processed
    │   ├── success.json
    │   └── declined.json
    ├── user-registered/               # → topic: user-registered
    │   └── new-signup.json
    └── inventory-updated/             # → topic: inventory-updated
        └── restock.json
```

### What Goes Inside the JSON File

The JSON should be the **Kafka message payload** — whatever gets deserialized by your `@KafkaListener`.

```json
// seeds/kafka/order-placed/standard-event.json
{
  "eventId": "EVT-001",
  "orderId": "ORD-001",
  "customerId": "CUST-123",
  "timestamp": "2024-01-15T10:30:00Z",
  "status": "PLACED",
  "totalAmount": 59.98
}
```

---

## MQ (Message Queue) Seeds

CovGen does not have built-in MQ annotation scanning (no `@JmsListener` regex yet), but you can still use it with **config overrides**.

### Recommended Folder Structure

Follow the Kafka pattern — use `mq` as the transport:

```
seeds/
└── mq/
    ├── order-queue/                   # → queue: order-queue
    │   ├── standard-message.json
    │   └── priority-message.json
    └── notification-queue/            # → queue: notification-queue
        └── email-notification.json
```

### Required: Add Config Overrides

Since CovGen can't auto-detect `@JmsListener` or `@RabbitListener` annotations, you must tell it which classes to map to. Create a `covgen.yaml`:

```yaml
seeds:
  overrides:
    - seed_pattern: "mq/order-queue/*"
      classes:
        - "com.example.messaging.OrderQueueListener"
        - "com.example.messaging.OrderMessageHandler"

    - seed_pattern: "mq/notification-queue/*"
      classes:
        - "com.example.notifications.NotificationListener"
```

---

## Multiple Files Per Endpoint

You can have **as many JSON files as you want** inside each operation/topic folder. Each file is a separate "seed" that CovGen analyzes independently.

Name files descriptively — the filename becomes part of the output variation names:

```
seeds/rest/orders/create-order/
├── happy-path.json          # → output: happy-path_branch_var_001.json
├── edge-case-empty.json     # → output: edge-case-empty_branch_var_001.json
└── bulk-order.json          # → output: bulk-order_branch_var_001.json
```

The **more varied your seeds are**, the better CovGen can generate targeted variations. Start with your existing test data.

---

## Verifying Your Structure

After organizing your seeds, run the `map` command to verify CovGen correctly understands your structure:

```bash
covgen map --seeds ./seeds --src /path/to/java/src
```

This prints a table showing each seed file, its detected transport, target endpoint/topic, and which Java classes it mapped to. Fix any issues before running `generate`.

---

## Quick Reference Cheat Sheet

```
# REST API (4 levels: rest / resource / operation / file.json)
seeds/rest/orders/create-order/base.json        → POST /orders
seeds/rest/orders/get-order/base.json           → GET /orders
seeds/rest/orders/update-order/base.json        → PUT /orders
seeds/rest/orders/delete-order/base.json        → DELETE /orders
seeds/rest/orders/patch-order/base.json         → PATCH /orders
seeds/rest/orders/list-orders/base.json         → GET /orders
seeds/rest/users/search-users/base.json         → GET /users
seeds/rest/payments/add-payment/base.json       → POST /payments

# Kafka (3 levels: kafka / topic / file.json)
seeds/kafka/order-placed/base.json              → topic: order-placed
seeds/kafka/payment-processed/base.json         → topic: payment-processed

# MQ (3 levels: mq / queue / file.json) — requires covgen.yaml overrides
seeds/mq/order-queue/base.json                  → queue: order-queue (manual mapping)
```
