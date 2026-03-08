# Getting Started with CovGen — Step by Step

## What You Need Before Starting

| Prerequisite | How to Check | How to Install |
|---|---|---|
| Python 3.10+ | `python3 --version` | `brew install python` (Mac) or [python.org](https://python.org) |
| Claude Code CLI | `claude --version` | `npm install -g @anthropic-ai/claude-code`, then run `claude` once to authenticate |
| A Java/Spring Boot microservice | You have the source code | — |
| A JaCoCo XML report | See Step 2 below | Run your tests with coverage enabled |

## Step 1: Get the Microservice Source Code

CovGen needs access to the **Java source code** on your local machine. It reads `.java` files to extract code snippets around uncovered lines — this is what the LLM uses to understand *what* the uncovered branches do and *what kind of input* would trigger them.

**Without the source code, CovGen can only tell you which lines are uncovered (from the JaCoCo XML), but it cannot generate meaningful variations.**

### What CovGen needs

The `--src` flag should point to the root directory containing your Java packages. CovGen recursively scans for `.java` files and indexes them by fully-qualified class name.

```bash
# Typical Maven project — point to the src/main/java directory:
--src /path/to/my-java-service/src/main/java

# Typical Gradle project — same convention:
--src /path/to/my-java-service/src/main/java

# Multi-module project — point to the specific module:
--src /path/to/my-java-service/order-service/src/main/java
```

### How to get the source code

**If you already work on the service:**
```bash
# You probably already have it cloned
ls /path/to/my-java-service/src/main/java
# Should show your package directories (com/, org/, etc.)
```

**If you're on a different team and need the code:**
```bash
# Clone the repo
git clone git@github.com:your-org/order-service.git
cd order-service

# Checkout the same branch/tag that produced the JaCoCo report
git checkout main  # or the specific release tag
```

**If the service is in a monorepo:**
```bash
# Point --src at just the module you care about
--src /path/to/monorepo/services/order-service/src/main/java
```

### Verify the source is accessible

```bash
# You should see .java files in package directories
find /path/to/my-java-service/src/main/java -name "*.java" | head -5
# com/example/orders/OrderController.java
# com/example/orders/OrderService.java
# ...
```

### Important: Source code must match the JaCoCo report

The JaCoCo XML references classes by fully-qualified name and line numbers. If the source code has changed since the report was generated, line numbers won't match and CovGen will extract the wrong code snippets.

**Best practice:** Generate the JaCoCo report and run CovGen against the same commit:

```bash
cd /path/to/my-java-service
git checkout <commit-that-produced-the-report>

# Now both the source and the JaCoCo XML agree on line numbers
```

## Step 2: Generate a JaCoCo Coverage Report

Go to your Java microservice project and run tests with coverage:

```bash
# If you use Maven:
cd /path/to/my-java-service
mvn clean test jacoco:report

# Your report is now at:
#   target/site/jacoco/jacoco.xml
```

```bash
# If you use Gradle:
cd /path/to/my-java-service
./gradlew test jacocoTestReport

# Your report is now at:
#   build/reports/jacoco/test/jacocoTestReport.xml
```

Verify the file exists:
```bash
ls -la target/site/jacoco/jacoco.xml
# or
ls -la build/reports/jacoco/test/jacocoTestReport.xml
```

## Step 3: Install CovGen

```bash
cd /Users/bhaskar/claudProjects/covgen
pip install -e ".[dev]"
```

Verify it works:
```bash
covgen --version
# Should print: covgen, version 0.1.0
```

## Step 4: Create Your Seed Data Folder

Create a folder with your existing test JSON payloads, organized by transport and endpoint:

```bash
mkdir -p my-seeds/rest/orders/create-order
mkdir -p my-seeds/rest/orders/get-order
```

Put your JSON request bodies in the appropriate folders:

```bash
# Example: a POST /orders request body
cat > my-seeds/rest/orders/create-order/happy-path.json << 'EOF'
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
EOF
```

```bash
# Example: a GET /orders request
cat > my-seeds/rest/orders/get-order/by-id.json << 'EOF'
{
  "orderId": "ORD-001"
}
EOF
```

**Folder naming rules:**
- `rest/{resource}/{operation}/{file}.json` — operation prefix determines HTTP method (`create-` = POST, `get-` = GET, `update-` = PUT, `delete-` = DELETE)
- `kafka/{topic-name}/{file}.json` — for Kafka consumer test data

See `howto_input.md` for the full naming reference.

## Step 5: Check Your Seed-to-Class Mapping

Before generating anything, verify CovGen correctly connects your seed files to Java classes:

```bash
covgen map \
  --seeds ./my-seeds \
  --src /path/to/my-java-service/src/main/java
```

You'll see a table like:

```
                    Seed-to-Class Mapping
┏━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Seed File               ┃ Transport ┃ Target ┃ Mapped Classes               ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ rest/orders/create-ord… │ rest      │ /orde… │ com.example.OrderController  │
│                         │           │        │ com.example.OrderService     │
│ rest/orders/get-order/… │ rest      │ /orde… │ com.example.OrderController  │
└─────────────────────────┴───────────┴────────┴──────────────────────────────┘
```

**If a seed shows "none found"**, it means CovGen couldn't auto-detect the mapping. Fix this by creating a `covgen.yaml` override:

```yaml
seeds:
  overrides:
    - seed_pattern: "rest/orders/create-order/*"
      classes:
        - "com.example.orders.OrderController"
        - "com.example.orders.OrderService"
        - "com.example.orders.OrderValidator"
```

Then re-run `covgen map --config covgen.yaml ...` to verify.

## Step 6: Analyze Coverage Gaps

> **Note:** This step requires all three inputs: seeds, JaCoCo XML, and Java source. If the source code doesn't match the JaCoCo report (different commit), line numbers will be wrong — see Step 1 for how to keep them in sync.

See what gaps exist without making any LLM calls:

```bash
covgen analyze \
  --seeds ./my-seeds \
  --jacoco /path/to/my-java-service/target/site/jacoco/jacoco.xml \
  --src /path/to/my-java-service/src/main/java \
  --verbose
```

You'll see:

```
Seeds loaded: 2
Classes with gaps: 3

                  Coverage Gaps Summary
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━┓
┃ Class                        ┃ Branch Gaps ┃ Instruction Gaps ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━┩
│ com.example.OrderController  │           3 │                6 │
│ com.example.OrderService     │           5 │                8 │
│ com.example.OrderValidator   │           2 │                4 │
└──────────────────────────────┴─────────────┴──────────────────┘

Branch gaps in com.example.OrderController:
  Line 45: 2 missed / 0 covered
  Line 62: 1 missed / 1 covered
  ...
```

This tells you what CovGen will try to cover. If you see zero gaps, your existing tests already cover everything.

## Step 7: Dry Run (Preview Without LLM Calls)

See what CovGen would do, without actually calling Claude:

```bash
covgen generate \
  --seeds ./my-seeds \
  --jacoco /path/to/my-java-service/target/site/jacoco/jacoco.xml \
  --src /path/to/my-java-service/src/main/java \
  --output ./generated-variations \
  --dry-run \
  --verbose
```

You'll see output like:

```
Loading seeds...
  Found 2 seed file(s)
Parsing JaCoCo report...
  Parsed 5 class(es)
Building source index...
Processing seeds...
  Mapped rest/orders/create-order/happy-path.json -> OrderController, OrderService
  [DRY RUN] Would invoke LLM for rest/orders/create-order/happy-path.json
    (branch phase, gaps 1-8, 3 snippet(s), prompt length: 5200 chars)
  [DRY RUN] Would invoke LLM for rest/orders/create-order/happy-path.json
    (instr phase, gaps 1-10, 4 snippet(s), prompt length: 6100 chars)
```

This confirms the pipeline works end-to-end before spending tokens.

## Step 8: Generate Variations (The Main Event)

Now run the full generation:

```bash
covgen generate \
  --seeds ./my-seeds \
  --jacoco /path/to/my-java-service/target/site/jacoco/jacoco.xml \
  --src /path/to/my-java-service/src/main/java \
  --output ./generated-variations \
  --verbose
```

This will:
1. Map each seed to Java classes
2. Find coverage gaps in those classes
3. Extract the relevant source code
4. Call Claude (via `claude` CLI) to analyze the code and generate variations
5. Write the output JSON files

**Options you might want to tweak:**

```bash
# Generate more variations per seed (default is 5)
--max-variations 10

# Only generate branch variations (skip instruction phase)
--phases branch

# Process multiple seeds in parallel
--concurrency 3

# Use a specific Claude model
--model claude-sonnet-4-20250514
```

## Step 9: Review the Output

```bash
ls ./generated-variations/rest/orders/create-order/
# happy-path_branch_var_001.json
# happy-path_branch_var_002.json
# happy-path_branch_var_003.json
# happy-path_instr_var_001.json
# happy-path_instr_var_002.json
```

Each file contains a JSON variation plus metadata:

```json
{
  "customerId": null,
  "items": [],
  "shippingAddress": {
    "street": "123 Main St",
    "city": "Springfield",
    "state": "IL",
    "zip": "INVALID"
  },
  "_rationale": "Sets customerId to null and items to empty array to trigger null check on line 45 and empty collection check on line 62",
  "_target_lines": [45, 62]
}
```

- `_rationale` explains why this variation was created
- `_target_lines` tells you which source lines it aims to cover

## Step 10: Use the Generated Variations

CovGen only generates JSON files — it does **not** send them to your service. You need to feed them into your test framework. How you do this depends on your setup:

**Option A: Manual testing** — Copy the JSON and use it in Postman, curl, or your IDE's HTTP client.

**Option B: Parameterized tests** — Point your test framework at the generated folder:

```java
// Example: JUnit 5 parameterized test reading from folder
@ParameterizedTest
@MethodSource("loadVariations")
void testOrderCreation(String jsonPayload) {
    mockMvc.perform(post("/orders")
        .contentType(MediaType.APPLICATION_JSON)
        .content(jsonPayload))
        .andExpect(status().isOk());
}

static Stream<String> loadVariations() throws IOException {
    return Files.walk(Path.of("./generated-variations/rest/orders/create-order"))
        .filter(p -> p.toString().endsWith(".json"))
        .map(p -> Files.readString(p));
}
```

**Option C: Script it** — Write a simple script to curl each variation:

```bash
for f in ./generated-variations/rest/orders/create-order/*.json; do
  echo "Testing: $f"
  curl -s -X POST http://localhost:8080/orders \
    -H "Content-Type: application/json" \
    -d @"$f" \
    -o /dev/null -w "HTTP %{http_code}\n"
done
```

## Step 11: Measure Improvement

Re-run your tests with the new data, regenerate the JaCoCo report, and compare:

```bash
# Run tests again (now including generated variations)
mvn clean test jacoco:report

# Run CovGen analyze again to see if gaps shrunk
covgen analyze \
  --seeds ./my-seeds \
  --jacoco /path/to/my-java-service/target/site/jacoco/jacoco.xml \
  --src /path/to/my-java-service/src/main/java
```

You should see fewer branch and instruction gaps than before.

---

## Complete Example: End to End

```bash
# 1. Get the microservice source code
git clone git@github.com:your-org/order-service.git
cd order-service
# Verify: find src/main/java -name "*.java" | head -5

# 2. Generate JaCoCo report
mvn clean test jacoco:report
# Verify: ls target/site/jacoco/jacoco.xml

# 3. Install CovGen
cd /Users/bhaskar/claudProjects/covgen && pip install -e ".[dev]"

# 4. Prep seeds (using your existing test data)
mkdir -p my-seeds/rest/orders/create-order
cp ~/my-test-data/order-request.json my-seeds/rest/orders/create-order/base.json

# 5. Check mapping
covgen map -s ./my-seeds -S ~/order-service/src/main/java

# 6. Analyze gaps
covgen analyze -s ./my-seeds -j ~/order-service/target/site/jacoco/jacoco.xml -S ~/order-service/src/main/java -v

# 7. Preview
covgen generate -s ./my-seeds -j ~/order-service/target/site/jacoco/jacoco.xml -S ~/order-service/src/main/java -o ./out --dry-run

# 8. Generate
covgen generate -s ./my-seeds -j ~/order-service/target/site/jacoco/jacoco.xml -S ~/order-service/src/main/java -o ./out -v

# 9. Review
ls ./out/rest/orders/create-order/
cat ./out/rest/orders/create-order/base_branch_var_001.json

# 10. Feed into tests and re-measure coverage
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `command not found: covgen` | `cd /Users/bhaskar/claudProjects/covgen && pip install -e .` |
| `command not found: claude` | `npm install -g @anthropic-ai/claude-code` then run `claude` to authenticate |
| `claude` hangs or errors | Run `claude` alone in terminal to check auth status |
| Mapping shows "none found" | Add overrides in `covgen.yaml` (see Step 4) |
| No gaps found | Your tests already cover everything, or the JaCoCo report is stale — re-run `mvn test jacoco:report` |
| Too few variations | Increase `--max-variations 10` |
| Too slow | Use `--phases branch` to skip instruction phase, or `--concurrency 3` |
| Generated JSON has `_rationale` field | That's metadata — strip fields starting with `_` before sending to your service |
