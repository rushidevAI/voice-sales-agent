import json

import pytest

import config
import knowledge


def make_context(tmp_path, products=None, text="Support is open weekdays."):
    (tmp_path / "info.md").write_text(text, encoding="utf-8")
    if products is not None:
        (tmp_path / "products.json").write_text(json.dumps(products), encoding="utf-8")
    return tmp_path


PRODUCTS = {"products": [{
    "name": "Widget Pro", "description": "A widget",
    "plans": [{"name": "Basic", "price_usd_per_month": 10, "features": ["a", "b"]}],
}]}


def test_context_text_loaded_and_json_excluded(tmp_path):
    ctx = make_context(tmp_path, PRODUCTS)
    text = knowledge.load_context_text(ctx)
    assert "Support is open weekdays." in text
    assert "Widget Pro" not in text  # products.json goes through tools, not the prompt


def test_context_is_truncated(tmp_path):
    ctx = make_context(tmp_path, text="x" * 500)
    assert knowledge.load_context_text(ctx, max_chars=100).count("x") == 100


def test_sample_marker_line_removed_from_prompt(tmp_path):
    ctx = make_context(tmp_path, text=f"<!-- {config.SAMPLE_MARKER} -->\nReal line")
    text = knowledge.load_context_text(ctx)
    assert config.SAMPLE_MARKER not in text
    assert "Real line" in text


def test_pricing_is_exact_and_partial_match_works(tmp_path):
    ctx = make_context(tmp_path, PRODUCTS)
    out = knowledge.pricing_text("widget", ctx)
    assert "10 dollars per month" in out
    assert "Basic" in out


def test_unknown_product_says_no_information(tmp_path):
    ctx = make_context(tmp_path, PRODUCTS)
    assert knowledge.pricing_text("Nonexistent", ctx) == "I don't have that information."


def test_empty_knowledge_fails_startup(tmp_path):
    with pytest.raises(knowledge.KnowledgeError):
        knowledge.check_knowledge_ready(tmp_path)


def test_sample_data_blocks_production(tmp_path, monkeypatch):
    ctx = make_context(tmp_path, {**PRODUCTS, "_sample": config.SAMPLE_MARKER})
    monkeypatch.setattr(config, "AGENT_ENV", "production")
    with pytest.raises(knowledge.KnowledgeError):
        knowledge.check_knowledge_ready(ctx)


def test_sample_data_only_warns_in_development(tmp_path, monkeypatch):
    ctx = make_context(tmp_path, {**PRODUCTS, "_sample": config.SAMPLE_MARKER})
    monkeypatch.setattr(config, "AGENT_ENV", "development")
    knowledge.check_knowledge_ready(ctx)  # must not raise


def test_bundled_sample_context_is_flagged():
    assert knowledge.contains_sample_data()


def test_long_file_cannot_push_out_later_files(tmp_path):
    (tmp_path / "a_long.md").write_text("A" * 5000, encoding="utf-8")
    (tmp_path / "z_faq.md").write_text("FAQ-MARKER " + "b" * 100, encoding="utf-8")
    text = knowledge.load_context_text(tmp_path, max_chars=1000)
    assert "FAQ-MARKER" in text


def test_other_text_formats_are_loaded_and_unsupported_ones_reported(tmp_path):
    (tmp_path / "faq.csv").write_text("q,a\nhours,9 to 6", encoding="utf-8")
    (tmp_path / "brochure.pdf").write_bytes(b"%PDF")
    assert "hours,9 to 6" in knowledge.load_context_text(tmp_path)
    report = "\n".join(knowledge.context_report(tmp_path))
    assert "faq.csv: loaded" in report and "brochure.pdf: IGNORED" in report


def test_product_overview_has_plan_names_without_prices(tmp_path):
    ctx = make_context(tmp_path, PRODUCTS)
    out = knowledge.product_overview_text(ctx)
    assert "Widget Pro" in out and "Basic" in out and "10" not in out


def test_dict_features_and_short_description_supported(tmp_path):
    products = {"products": [{
        "name": "Suite X",
        "short_description": "All-in-one platform",
        "plans": [{
            "name": "Pro",
            "price_usd_per_month": 50,
            "yearly_price_usd": 500,
            "features": [{"name": "Projects", "description": "Track tasks"}],
        }],
    }]}
    ctx = make_context(tmp_path, products)
    assert "All-in-one platform" in knowledge.product_overview_text(ctx)
    assert "All-in-one platform" in knowledge.list_products_text(ctx)
    pricing = knowledge.pricing_text("suite", ctx)
    assert "50 dollars per month" in pricing
    assert "500 dollars per year" in pricing
    assert "Includes Projects." in pricing


def test_bundled_products_json_formats_pricing_without_error():
    out = knowledge.pricing_text()
    assert "Premium Software Suite" in out
    assert "99 dollars per month" in out
    assert "990 dollars per year" in out
    assert "Customer Management" in out


def test_bundled_context_fits_without_truncation_and_matches_company_name():
    full_text = knowledge.load_context_text(max_chars=1_000_000)
    assert len(full_text) <= config.MAX_CONTEXT_CHARS
    company_name = knowledge.load_products()["company"]["name"]
    assert company_name == "Acme Business Software"
    assert company_name in full_text
