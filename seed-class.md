# Seed-to-Class Mapping in CovGen

## How It Works

CovGen needs to know which Java classes are relevant to each seed file. When you run `covgen map` or `covgen generate`, it tries three strategies in priority order:

1. **Config overrides** (manual, highest priority) — explicit mappings in `covgen.yaml`
2. **Annotation scan** (most reliable auto-detection) — regex for Spring Boot annotations
3. **Convention matching** (heuristic fallback) — fuzzy class name matching from folder path

If strategy 1 finds a match, strategies 2 and 3 are skipped. If strategy 2 finds matches, strategy 3 is skipped.

---

## Strategy 1: Config Overrides (Manual)

You define explicit mappings in `covgen.yaml`. This always wins over auto-detection.

Create a `covgen.yaml` file:

```yaml
seeds:
  overrides:
    # Exact path match
    - seed_pattern: "rest/orders/create-order/*"
      classes:
        - "com.example.orders.OrderController"
        - "com.example.orders.OrderService"
        - "com.example.orders.OrderValidator"

    # Glob pattern — all order seeds
    - seed_pattern: "rest/orders/*"
      classes:
        - "com.example.orders.OrderController"
        - "com.example.orders.OrderService"

    # Kafka topic
    - seed_pattern: "kafka/order-placed/*"
      classes:
        - "com.example.messaging.OrderPlacedListener"
        - "com.example.orders.OrderService"

    # MQ (no auto-detection support, override required)
    - seed_pattern: "mq/order-queue/*"
      classes:
        - "com.example.messaging.OrderQueueListener"

mapping:
  # Optional: exclude framework classes from convention matching
  exclude_packages:
    - "org.springframework"
    - "java.lang"
```

Then pass it to any command:

```bash
covgen map -s ./my-seeds -S /path/to/src/main/java --config covgen.yaml
```

**When to use overrides:**
- Auto-detection shows "none found" for a seed
- Auto-detection maps to wrong classes
- You use transports without annotation support (MQ, gRPC, GraphQL)
- You want to include classes that aren't directly annotated (validators, mappers, utilities)

---

## Strategy 2: Annotation Scan (Automatic)

CovGen reads every `.java` file under `--src` and uses regex to find Spring Boot annotations. It matches the URL path or topic name from the annotation against the `resource` folder name in your seed path.

### REST annotations detected

| Annotation | Example | Matches Seed |
|---|---|---|
| `@PostMapping("/orders")` | `OrderController.java` | `rest/orders/create-order/*.json` |
| `@GetMapping("/orders/{id}")` | `OrderController.java` | `rest/orders/get-order/*.json` |
| `@PutMapping("/orders")` | `OrderController.java` | `rest/orders/update-order/*.json` |
| `@DeleteMapping("/orders/{id}")` | `OrderController.java` | `rest/orders/delete-order/*.json` |
| `@PatchMapping("/orders/{id}")` | `OrderController.java` | `rest/orders/patch-order/*.json` |
| `@RequestMapping(value="/orders", method=RequestMethod.POST)` | `OrderController.java` | `rest/orders/create-order/*.json` |

Class-level `@RequestMapping` prefixes are also handled:

```java
@RestController
@RequestMapping("/api/v1")       // ← class-level prefix
public class OrderController {
    @PostMapping("/orders")       // ← CovGen sees "/api/v1/orders"
    public Order createOrder(...) { ... }
}
```

For this to match `rest/orders/...` seeds, the path comparison uses the resource name (`/orders`). If the prefix causes a mismatch, use a config override.

### Kafka annotations detected

| Annotation | Example | Matches Seed |
|---|---|---|
| `@KafkaListener(topics = "order-placed")` | `OrderEventListener.java` | `kafka/order-placed/*.json` |
| `@KafkaListener(topics = {"order-placed", "order-updated"})` | `OrderEventListener.java` | `kafka/order-placed/*.json` and `kafka/order-updated/*.json` |

### What is NOT auto-detected

These require manual config overrides:

- `@JmsListener` (ActiveMQ / MQ)
- `@RabbitListener` (RabbitMQ)
- `@GrpcService` / gRPC endpoints
- `@GraphQLMutation` / GraphQL resolvers
- Custom annotation-based routing

---

## Strategy 3: Convention Matching (Heuristic)

If no annotation match is found, CovGen derives class name fragments from your seed folder path and does a case-insensitive substring match against all class names in the source tree.

### REST seeds

Seed at `rest/orders/create-order/happy-path.json` generates these fragments:

| Fragment | Why |
|---|---|
| `Order` | Singular of resource `orders` |
| `Orders` | Resource name as-is |
| `OrderController` | Resource + `Controller` |
| `OrderService` | Resource + `Service` |
| `CreateOrder` | PascalCase of operation |

Any class containing these substrings (case-insensitive) is matched.

### Kafka seeds

Seed at `kafka/order-placed/standard-event.json` generates:

| Fragment | Why |
|---|---|
| `OrderPlaced` | PascalCase of topic `order-placed` |
| `OrderPlacedListener` | Topic + `Listener` |
| `OrderPlacedHandler` | Topic + `Handler` |
| `OrderPlacedConsumer` | Topic + `Consumer` |

### Convention matching limitations

- Can produce false positives (e.g., `OrderReport` matches fragment `Order`)
- Doesn't understand class relationships (won't find `PaymentValidator` from an `orders` seed)
- Works best for standard naming conventions (Controller, Service, Listener, Handler)

---

## The Debug Workflow

```bash
# 1. Run map without config — see what auto-detection finds
covgen map -s ./my-seeds -S /path/to/src/main/java

# 2. Look for "none found" rows — those need overrides

# 3. Look for wrong mappings — those need overrides too

# 4. Create covgen.yaml with overrides for the problematic ones

# 5. Re-run map with config — verify everything maps correctly
covgen map -s ./my-seeds -S /path/to/src/main/java --config covgen.yaml

# 6. Now use the same config for generate
covgen generate -s ./my-seeds -j ./jacoco.xml -S /path/to/src/main/java \
  --config covgen.yaml -o ./out
```

---

## How to Find the Right Class Names for Overrides

If you're not sure which fully-qualified class names to put in your overrides:

### From the JaCoCo report (shows classes with coverage gaps)

```bash
covgen analyze -s ./my-seeds -j ./jacoco.xml -S /path/to/src/main/java
# Output shows: com.example.orders.OrderController, com.example.orders.OrderService, etc.
```

### From the source code (search for annotations)

```bash
grep -rn "@PostMapping\|@GetMapping\|@KafkaListener" /path/to/src/main/java
# OrderController.java:25:    @PostMapping("/orders")
# OrderEventListener.java:12: @KafkaListener(topics = "order-placed")
```

### From the JaCoCo XML directly (all instrumented classes)

```bash
grep 'class name=' jacoco.xml | head -20
# <class name="com/example/orders/OrderController" ...>
# <class name="com/example/orders/OrderService" ...>
#
# Convert slashes to dots for the config:
#   com/example/orders/OrderController → com.example.orders.OrderController
```

---

## Package Filters

You can narrow which classes convention matching considers:

```yaml
mapping:
  # Only match classes in these packages
  include_packages:
    - "com.example.orders"
    - "com.example.payments"

  # Never match classes in these packages
  exclude_packages:
    - "org.springframework"
    - "java.lang"
    - "com.example.config"

  # How deep to trace dependencies (default: 2)
  dependency_depth: 2
```

`exclude_packages` is useful when convention matching picks up framework classes or configuration classes that aren't relevant to your test data.

---

## Common Patterns

### One seed maps to many classes

Typical for a REST endpoint that touches controller + service + validator:

```yaml
- seed_pattern: "rest/orders/create-order/*"
  classes:
    - "com.example.orders.OrderController"
    - "com.example.orders.OrderService"
    - "com.example.orders.OrderValidator"
    - "com.example.orders.OrderMapper"
```

CovGen will look for coverage gaps in **all** listed classes and generate variations targeting any of them.

### Many seeds map to the same class

Multiple operations hit the same controller — this happens automatically since annotation scan checks each seed independently.

### Shared services

If `OrderService` is used by both the REST controller and the Kafka listener, list it in both overrides:

```yaml
- seed_pattern: "rest/orders/*"
  classes:
    - "com.example.orders.OrderController"
    - "com.example.orders.OrderService"

- seed_pattern: "kafka/order-placed/*"
  classes:
    - "com.example.messaging.OrderPlacedListener"
    - "com.example.orders.OrderService"  # same service, different entry point
```
