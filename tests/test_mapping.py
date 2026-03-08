"""Tests for covgen.mapping modules: convention, annotation_scan, and engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from covgen.config import CovGenConfig, MappingConfig, SeedOverride
from covgen.mapping.annotation_scan import scan_for_kafka_listener, scan_for_rest_mapping
from covgen.mapping.convention import derive_class_fragments, match_by_convention
from covgen.mapping.engine import MappingEngine
from covgen.seed.models import EndpointTarget, SeedFile

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sample_source"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_seed(
    transport: str,
    resource: str,
    operation: str = "",
    relative_path: str = "seeds/test.json",
) -> SeedFile:
    """Create a minimal SeedFile for testing."""
    return SeedFile(
        file_path=Path("/fake") / relative_path,
        relative_path=Path(relative_path),
        target=EndpointTarget(
            transport=transport,
            resource=resource,
            operation=operation,
        ),
        data={},
        name=Path(relative_path).stem,
    )


# ===========================================================================
# derive_class_fragments
# ===========================================================================


class TestDeriveClassFragmentsRest:
    """Tests for derive_class_fragments with REST seeds."""

    def test_orders_resource(self) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        fragments = derive_class_fragments(seed)
        assert "Order" in fragments
        assert "Orders" in fragments
        assert "OrderController" in fragments
        assert "OrderService" in fragments

    def test_includes_operation_pascal(self) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        fragments = derive_class_fragments(seed)
        assert "CreateOrder" in fragments

    def test_singular_resource(self) -> None:
        seed = _make_seed("rest", "payment", "create-payment")
        fragments = derive_class_fragments(seed)
        # "payment" has no trailing s, so singular == pascal
        assert "Payment" in fragments
        assert "PaymentController" in fragments
        assert "PaymentService" in fragments


class TestDeriveClassFragmentsKafka:
    """Tests for derive_class_fragments with Kafka seeds."""

    def test_order_placed_topic(self) -> None:
        seed = _make_seed("kafka", "order-placed")
        fragments = derive_class_fragments(seed)
        assert "OrderPlaced" in fragments
        assert "OrderPlacedListener" in fragments
        assert "OrderPlacedHandler" in fragments
        assert "OrderPlacedConsumer" in fragments

    def test_snake_case_topic(self) -> None:
        seed = _make_seed("kafka", "payment_processed")
        fragments = derive_class_fragments(seed)
        assert "PaymentProcessed" in fragments
        assert "PaymentProcessedListener" in fragments


# ===========================================================================
# match_by_convention
# ===========================================================================


class TestMatchByConvention:
    """Tests for match_by_convention."""

    def test_finds_matching_classes(self) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        all_classes = [
            "com.example.orders.OrderController",
            "com.example.orders.OrderService",
            "com.example.payments.PaymentController",
            "com.example.util.StringUtils",
        ]
        matched = match_by_convention(seed, all_classes)
        assert "com.example.orders.OrderController" in matched
        assert "com.example.orders.OrderService" in matched

    def test_does_not_match_unrelated_classes(self) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        all_classes = [
            "com.example.payments.PaymentController",
            "com.example.util.StringUtils",
        ]
        matched = match_by_convention(seed, all_classes)
        assert matched == []

    def test_case_insensitive_matching(self) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        all_classes = ["com.example.ordercontroller"]
        matched = match_by_convention(seed, all_classes)
        assert "com.example.ordercontroller" in matched

    def test_kafka_convention_match(self) -> None:
        seed = _make_seed("kafka", "order-placed")
        all_classes = [
            "com.example.listeners.OrderPlacedListener",
            "com.example.util.StringUtils",
        ]
        matched = match_by_convention(seed, all_classes)
        assert "com.example.listeners.OrderPlacedListener" in matched
        assert "com.example.util.StringUtils" not in matched


# ===========================================================================
# scan_for_rest_mapping
# ===========================================================================


class TestScanForRestMapping:
    """Tests for scan_for_rest_mapping."""

    def test_finds_post_mapping_in_fixture(self) -> None:
        java_file = FIXTURES_DIR / "com" / "example" / "orders" / "OrderController.java"
        source = java_file.read_text()
        results = scan_for_rest_mapping(source)
        methods_and_paths = results
        # The fixture has @RequestMapping("/api/v1") at class level
        # and @PostMapping("/orders") at method level
        assert ("POST", "/api/v1/orders") in methods_and_paths

    def test_finds_get_mapping_in_fixture(self) -> None:
        java_file = FIXTURES_DIR / "com" / "example" / "orders" / "OrderController.java"
        source = java_file.read_text()
        results = scan_for_rest_mapping(source)
        assert ("GET", "/api/v1/orders/{id}") in results

    def test_finds_payment_post_mapping(self) -> None:
        java_file = FIXTURES_DIR / "com" / "example" / "payments" / "PaymentController.java"
        source = java_file.read_text()
        results = scan_for_rest_mapping(source)
        assert ("POST", "/api/v1/payments") in results

    def test_no_mapping_in_service(self) -> None:
        java_file = FIXTURES_DIR / "com" / "example" / "orders" / "OrderService.java"
        source = java_file.read_text()
        results = scan_for_rest_mapping(source)
        assert results == []

    def test_simple_post_mapping(self) -> None:
        source = '''
@RestController
public class MyController {
    @PostMapping("/orders")
    public void create() {}
}
'''
        results = scan_for_rest_mapping(source)
        assert ("POST", "/orders") in results


# ===========================================================================
# scan_for_kafka_listener
# ===========================================================================


class TestScanForKafkaListener:
    """Tests for scan_for_kafka_listener."""

    def test_single_topic(self) -> None:
        source = '''
@Service
public class OrderEventConsumer {
    @KafkaListener(topics = "order-placed")
    public void onOrderPlaced(String message) {}
}
'''
        topics = scan_for_kafka_listener(source)
        assert topics == ["order-placed"]

    def test_multiple_topics(self) -> None:
        source = '''
@Service
public class MultiConsumer {
    @KafkaListener(topics = {"order-placed", "order-cancelled"})
    public void onEvent(String message) {}
}
'''
        topics = scan_for_kafka_listener(source)
        assert "order-placed" in topics
        assert "order-cancelled" in topics

    def test_no_kafka_annotation(self) -> None:
        source = '''
@Service
public class PlainService {
    public void doWork() {}
}
'''
        topics = scan_for_kafka_listener(source)
        assert topics == []

    def test_multiple_listeners(self) -> None:
        source = '''
@Service
public class MultiListener {
    @KafkaListener(topics = "topic-a")
    public void onA(String msg) {}

    @KafkaListener(topics = "topic-b")
    public void onB(String msg) {}
}
'''
        topics = scan_for_kafka_listener(source)
        assert "topic-a" in topics
        assert "topic-b" in topics


# ===========================================================================
# MappingEngine
# ===========================================================================


class TestMappingEngine:
    """Tests for MappingEngine.resolve_classes."""

    @pytest.fixture
    def default_engine(self) -> MappingEngine:
        return MappingEngine(FIXTURES_DIR, CovGenConfig())

    def test_resolve_classes_finds_order_classes(
        self, default_engine: MappingEngine
    ) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        classes = default_engine.resolve_classes(seed)
        assert len(classes) > 0
        fq_names = classes
        # Convention should match OrderController and OrderService
        assert any("OrderController" in c for c in fq_names)
        assert any("OrderService" in c for c in fq_names)

    def test_resolve_classes_deduplicates(
        self, default_engine: MappingEngine
    ) -> None:
        seed = _make_seed("rest", "orders", "create-order")
        classes = default_engine.resolve_classes(seed)
        assert len(classes) == len(set(classes))

    def test_config_override_takes_priority(self) -> None:
        override = SeedOverride(
            seed_pattern="seeds/test.json",
            classes=["com.override.SpecialHandler"],
        )
        config = CovGenConfig(seed_overrides=[override])
        engine = MappingEngine(FIXTURES_DIR, config)
        seed = _make_seed("rest", "orders", "create-order", "seeds/test.json")
        classes = engine.resolve_classes(seed)
        assert classes == ["com.override.SpecialHandler"]

    def test_config_override_glob_pattern(self) -> None:
        override = SeedOverride(
            seed_pattern="seeds/*.json",
            classes=["com.override.CatchAll"],
        )
        config = CovGenConfig(seed_overrides=[override])
        engine = MappingEngine(FIXTURES_DIR, config)
        seed = _make_seed("rest", "orders", "create-order", "seeds/anything.json")
        classes = engine.resolve_classes(seed)
        assert classes == ["com.override.CatchAll"]

    def test_no_override_falls_through(self) -> None:
        override = SeedOverride(
            seed_pattern="other/*.json",
            classes=["com.override.Nope"],
        )
        config = CovGenConfig(seed_overrides=[override])
        engine = MappingEngine(FIXTURES_DIR, config)
        seed = _make_seed("rest", "orders", "create-order", "seeds/test.json")
        classes = engine.resolve_classes(seed)
        # Should NOT return the override since pattern doesn't match
        assert "com.override.Nope" not in classes

    def test_include_packages_filter(self) -> None:
        config = CovGenConfig(
            mapping=MappingConfig(include_packages=["com.example.orders"])
        )
        engine = MappingEngine(FIXTURES_DIR, config)
        seed = _make_seed("rest", "orders", "create-order")
        classes = engine.resolve_classes(seed)
        for c in classes:
            assert c.startswith("com.example.orders")

    def test_exclude_packages_filter(self) -> None:
        config = CovGenConfig(
            mapping=MappingConfig(exclude_packages=["com.example.orders"])
        )
        engine = MappingEngine(FIXTURES_DIR, config)
        seed = _make_seed("rest", "orders", "create-order")
        classes = engine.resolve_classes(seed)
        for c in classes:
            assert not c.startswith("com.example.orders")
