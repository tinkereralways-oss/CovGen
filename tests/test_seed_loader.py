"""Tests for seed loader and EndpointTarget models."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from covgen.seed.loader import load_seeds
from covgen.seed.models import EndpointTarget, _derive_http_method

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLE_SEEDS = FIXTURES_DIR / "sample_seeds"


# ---------------------------------------------------------------------------
# Happy-path loading
# ---------------------------------------------------------------------------


class TestLoadRestSeeds:
    """Loading REST seeds from sample_seeds/rest/."""

    def test_rest_seeds_found(self):
        seeds = load_seeds(SAMPLE_SEEDS)
        rest_seeds = [s for s in seeds if s.target.transport == "rest"]
        assert len(rest_seeds) == 2

    def test_create_order_seed(self):
        seeds = load_seeds(SAMPLE_SEEDS)
        create = [s for s in seeds if s.name == "happy-path"]
        assert len(create) == 1
        seed = create[0]
        assert seed.target.transport == "rest"
        assert seed.target.resource == "orders"
        assert seed.target.operation == "create-order"
        assert seed.data["orderId"] == "ORD-001"

    def test_get_order_seed(self):
        seeds = load_seeds(SAMPLE_SEEDS)
        get = [s for s in seeds if s.name == "basic"]
        assert len(get) == 1
        seed = get[0]
        assert seed.target.transport == "rest"
        assert seed.target.resource == "orders"
        assert seed.target.operation == "get-order"


class TestLoadKafkaSeeds:
    """Loading Kafka seeds from sample_seeds/kafka/."""

    def test_kafka_seeds_found(self):
        seeds = load_seeds(SAMPLE_SEEDS)
        kafka_seeds = [s for s in seeds if s.target.transport == "kafka"]
        assert len(kafka_seeds) == 1

    def test_standard_event_seed(self):
        seeds = load_seeds(SAMPLE_SEEDS)
        kafka = [s for s in seeds if s.target.transport == "kafka"]
        seed = kafka[0]
        assert seed.name == "standard-event"
        assert seed.target.resource == "order-placed"
        assert seed.target.operation == ""
        assert seed.data["eventType"] == "ORDER_PLACED"


# ---------------------------------------------------------------------------
# EndpointTarget properties
# ---------------------------------------------------------------------------


class TestEndpointTargetProperties:
    def test_rest_http_method(self):
        t = EndpointTarget(transport="rest", resource="orders", operation="create-order")
        assert t.http_method == "POST"

    def test_rest_path(self):
        t = EndpointTarget(transport="rest", resource="orders", operation="create-order")
        assert t.path == "/orders"

    def test_rest_topic_is_none(self):
        t = EndpointTarget(transport="rest", resource="orders", operation="create-order")
        assert t.topic is None

    def test_kafka_http_method_is_none(self):
        t = EndpointTarget(transport="kafka", resource="order-placed", operation="")
        assert t.http_method is None

    def test_kafka_path_is_none(self):
        t = EndpointTarget(transport="kafka", resource="order-placed", operation="")
        assert t.path is None

    def test_kafka_topic(self):
        t = EndpointTarget(transport="kafka", resource="order-placed", operation="")
        assert t.topic == "order-placed"


# ---------------------------------------------------------------------------
# _derive_http_method
# ---------------------------------------------------------------------------


class TestDeriveHttpMethod:
    @pytest.mark.parametrize(
        "operation, expected",
        [
            ("create-order", "POST"),
            ("get-order", "GET"),
            ("update-order", "PUT"),
            ("delete-order", "DELETE"),
            ("patch-order", "PATCH"),
            ("unknown-thing", "POST"),  # fallback
            ("add-item", "POST"),
            ("list-orders", "GET"),
            ("find-order", "GET"),
            ("search-results", "GET"),
            ("edit-profile", "PUT"),
            ("modify-settings", "PUT"),
            ("remove-item", "DELETE"),
        ],
    )
    def test_prefix_mapping(self, operation: str, expected: str):
        assert _derive_http_method(operation) == expected

    def test_no_hyphen_uses_whole_word(self):
        assert _derive_http_method("create") == "POST"

    def test_case_insensitive(self):
        assert _derive_http_method("CREATE-order") == "POST"


# ---------------------------------------------------------------------------
# Error cases
# ---------------------------------------------------------------------------


class TestLoadSeedsErrors:
    def test_missing_directory_raises(self):
        with pytest.raises(FileNotFoundError):
            load_seeds(Path("/nonexistent/seeds"))

    def test_invalid_folder_depth_raises(self, tmp_path):
        # REST needs transport/resource/operation/file.json (4 parts).
        # Put a file at depth 2 under rest/ to trigger ValueError.
        bad = tmp_path / "rest" / "shallow.json"
        bad.parent.mkdir(parents=True)
        bad.write_text("{}")
        with pytest.raises(ValueError, match="Invalid REST seed path"):
            load_seeds(tmp_path)

    def test_non_json_files_skipped(self, tmp_path):
        # Create a valid REST seed
        valid = tmp_path / "rest" / "orders" / "create-order" / "seed.json"
        valid.parent.mkdir(parents=True)
        valid.write_text('{"key": "value"}')
        # Create a non-JSON file at the same level
        txt = tmp_path / "rest" / "orders" / "create-order" / "readme.txt"
        txt.write_text("ignore me")
        seeds = load_seeds(tmp_path)
        assert len(seeds) == 1
        assert seeds[0].name == "seed"


# ---------------------------------------------------------------------------
# Sorting
# ---------------------------------------------------------------------------


class TestSeedSorting:
    def test_sorted_by_relative_path(self):
        seeds = load_seeds(SAMPLE_SEEDS)
        paths = [str(s.relative_path) for s in seeds]
        assert paths == sorted(paths)
