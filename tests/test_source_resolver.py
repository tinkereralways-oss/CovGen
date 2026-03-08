"""Tests for covgen.source.resolver.SourceResolver."""

from __future__ import annotations

from pathlib import Path

import pytest

from covgen.source.resolver import SourceResolver

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sample_source"


@pytest.fixture
def resolver() -> SourceResolver:
    """Create a SourceResolver rooted at the fixture sample_source directory."""
    return SourceResolver(FIXTURES_DIR)


class TestSourceResolverFindsJavaFiles:
    """SourceResolver should discover .java files under the fixture directory."""

    def test_finds_all_fixture_java_files(self, resolver: SourceResolver) -> None:
        names = resolver.all_class_names
        assert len(names) == 3, f"Expected 3 Java files indexed, got {len(names)}: {names}"

    def test_indexed_files_are_java(self, resolver: SourceResolver) -> None:
        for fq_name in resolver.all_class_names:
            path = resolver.resolve(fq_name)
            assert path is not None
            assert path.suffix == ".java"


class TestResolveMethod:
    """Tests for SourceResolver.resolve()."""

    def test_resolve_returns_correct_path_for_order_controller(
        self, resolver: SourceResolver
    ) -> None:
        path = resolver.resolve("com.example.orders.OrderController")
        assert path is not None
        assert path.name == "OrderController.java"
        assert path.exists()

    def test_resolve_returns_correct_path_for_order_service(
        self, resolver: SourceResolver
    ) -> None:
        path = resolver.resolve("com.example.orders.OrderService")
        assert path is not None
        assert path.name == "OrderService.java"

    def test_resolve_returns_correct_path_for_payment_controller(
        self, resolver: SourceResolver
    ) -> None:
        path = resolver.resolve("com.example.payments.PaymentController")
        assert path is not None
        assert path.name == "PaymentController.java"

    def test_resolve_returns_none_for_nonexistent_class(
        self, resolver: SourceResolver
    ) -> None:
        result = resolver.resolve("com.example.nonexistent.FooBar")
        assert result is None

    def test_resolve_returns_none_for_empty_string(
        self, resolver: SourceResolver
    ) -> None:
        result = resolver.resolve("")
        assert result is None


class TestAllClassNames:
    """Tests for SourceResolver.all_class_names property."""

    def test_all_class_names_returns_list(self, resolver: SourceResolver) -> None:
        names = resolver.all_class_names
        assert isinstance(names, list)

    def test_all_class_names_contains_expected_classes(
        self, resolver: SourceResolver
    ) -> None:
        names = resolver.all_class_names
        assert "com.example.orders.OrderController" in names
        assert "com.example.orders.OrderService" in names
        assert "com.example.payments.PaymentController" in names

    def test_all_class_names_returns_new_list_each_call(
        self, resolver: SourceResolver
    ) -> None:
        names1 = resolver.all_class_names
        names2 = resolver.all_class_names
        assert names1 == names2
        assert names1 is not names2  # should be a fresh list


class TestSourceResolverEdgeCases:
    """Edge case tests for SourceResolver."""

    def test_nonexistent_src_root(self, tmp_path: Path) -> None:
        resolver = SourceResolver(tmp_path / "does_not_exist")
        assert resolver.all_class_names == []

    def test_empty_directory(self, tmp_path: Path) -> None:
        resolver = SourceResolver(tmp_path)
        assert resolver.all_class_names == []
