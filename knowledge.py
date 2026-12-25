"""Loads the company knowledge base from the context/ folder.

- .md / .txt files are pasted into the agent prompt (capped by MAX_CONTEXT_CHARS).
- products.json is NOT pasted into the prompt. Agents read it through tools so
  prices and plans are always exact.
"""
import json
import logging
from pathlib import Path

import config

logger = logging.getLogger("knowledge")

TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json"}  # products.json is handled separately
PRODUCTS_FILE = "products.json"


class KnowledgeError(RuntimeError):
    pass


def _clean(text: str) -> str:
    """Drop the sample marker line so it never reaches the prompt."""
    return "\n".join(
        line for line in text.splitlines() if config.SAMPLE_MARKER not in line
    ).strip()


def _context_files(context_dir: Path) -> list[Path]:
    return [
        p for p in sorted(context_dir.glob("*"))
        if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES and p.name != PRODUCTS_FILE
    ]


def load_context_text(context_dir: Path | None = None, max_chars: int | None = None) -> str:
    """All readable context files joined together.

    If the total is over max_chars, every file gets an equal share, so a long file
    can no longer push the later files (for example the technical FAQ) out of the prompt.
    """
    context_dir = context_dir or config.CONTEXT_DIR
    max_chars = max_chars or config.MAX_CONTEXT_CHARS
    if not context_dir.exists():
        return ""

    bodies: list[tuple[str, str]] = []
    for path in _context_files(context_dir):
        try:
            body = _clean(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Skipping unreadable context file %s: %s", path.name, exc)
            continue
        if body:
            bodies.append((path.name, body))

    total = sum(len(b) for _, b in bodies)
    if total > max_chars and bodies:
        share = max_chars // len(bodies)
        logger.warning(
            "Context is %d characters (limit %d). Each file is cut to %d. Shorten your files or raise MAX_CONTEXT_CHARS.",
            total, max_chars, share,
        )
        bodies = [(name, body[:share]) for name, body in bodies]

    return "\n\n".join(f"=== {name} ===\n{body}" for name, body in bodies)


def context_report(context_dir: Path | None = None) -> list[str]:
    """One line per file in context/, saying whether the agent can use it."""
    context_dir = context_dir or config.CONTEXT_DIR
    lines: list[str] = []
    if not context_dir.exists():
        return [f"{context_dir} does not exist"]
    for path in sorted(context_dir.glob("*")):
        if not path.is_file():
            continue
        if path.name == PRODUCTS_FILE:
            lines.append(f"{path.name}: used by the pricing and product tools")
        elif path.suffix.lower() in TEXT_SUFFIXES:
            try:
                size = len(path.read_text(encoding="utf-8", errors="ignore"))
            except OSError as exc:
                lines.append(f"{path.name}: ERROR reading ({exc})")
                continue
            lines.append(f"{path.name}: loaded into the prompt ({size} characters)")
        else:
            lines.append(f"{path.name}: IGNORED (unsupported type {path.suffix or 'none'}; convert to .md or .txt)")
    return lines


def load_products(context_dir: Path | None = None) -> dict:
    context_dir = context_dir or config.CONTEXT_DIR
    path = context_dir / PRODUCTS_FILE
    if not path.exists():
        return {"products": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KnowledgeError(f"{PRODUCTS_FILE} is not valid JSON: {exc}") from exc
    data.setdefault("products", [])
    return data


def contains_sample_data(context_dir: Path | None = None) -> bool:
    context_dir = context_dir or config.CONTEXT_DIR
    if not context_dir.exists():
        return False
    for path in context_dir.glob("*"):
        if path.is_file():
            try:
                if config.SAMPLE_MARKER in path.read_text(encoding="utf-8"):
                    return True
            except (OSError, UnicodeDecodeError):
                continue
    return False


def check_knowledge_ready(context_dir: Path | None = None) -> None:
    """Called at startup. Fails loudly instead of letting agents invent facts."""
    context_dir = context_dir or config.CONTEXT_DIR
    if not load_context_text(context_dir) and not load_products(context_dir)["products"]:
        raise KnowledgeError(
            f"No company knowledge found in {context_dir}. Add .md/.txt files and products.json."
        )
    if contains_sample_data(context_dir):
        message = (
            f"The {context_dir.name}/ folder still contains {config.SAMPLE_MARKER}. "
            "Replace it with your real company information."
        )
        if config.AGENT_ENV == "production":
            raise KnowledgeError(message + " Refusing to start in production.")
        logger.warning(message)


def _find_product(name: str, products: list[dict]) -> dict | None:
    wanted = name.strip().lower()
    for product in products:
        if product.get("name", "").lower() == wanted:
            return product
    for product in products:  # partial match, e.g. "premium" -> "Premium Software Suite"
        if wanted and wanted in product.get("name", "").lower():
            return product
    return None


def _product_description(product: dict) -> str:
    return (product.get("description") or product.get("short_description") or "").strip()


def _feature_names(features: list) -> list[str]:
    names: list[str] = []
    for item in features:
        if isinstance(item, dict):
            name = str(item.get("name", "")).strip()
            if name:
                names.append(name)
        elif item:
            names.append(str(item).strip())
    return names


def product_overview_text(context_dir: Path | None = None) -> str:
    """Short product list for the prompt: names, descriptions and plan names. Prices come from the tool."""
    lines = []
    for p in load_products(context_dir)["products"]:
        plans = ", ".join(pl.get("name", "") for pl in p.get("plans", []) if pl.get("name"))
        line = f"- {p.get('name', '')}: {_product_description(p)}".rstrip(": ")
        if plans:
            line += f" (plans: {plans})"
        lines.append(line)
    return "\n".join(lines)


def list_products_text(context_dir: Path | None = None) -> str:
    products = load_products(context_dir)["products"]
    if not products:
        return "I don't have that information."
    return "\n".join(f"{p['name']}: {_product_description(p)}".rstrip(": ") for p in products)


def pricing_text(product_name: str = "", context_dir: Path | None = None) -> str:
    """Exact plans and prices for one product (or all products if name is empty)."""
    products = load_products(context_dir)["products"]
    if not products:
        return "I don't have that information."

    if product_name.strip():
        match = _find_product(product_name, products)
        if match is None:
            return "I don't have that information."
        products = [match]

    lines: list[str] = []
    for product in products:
        plans = product.get("plans", [])
        if not plans:
            lines.append(f"{product['name']}: I don't have pricing information.")
            continue
        for plan in plans:
            price = plan.get("price_usd_per_month")
            yearly = plan.get("yearly_price_usd")
            price_text = f"{price} dollars per month" if price is not None else "price on request"
            if yearly is not None:
                price_text += f", or {yearly} dollars per year"
            features = ", ".join(_feature_names(plan.get("features", [])))
            line = f"{product['name']}, {plan.get('name', 'plan')} plan: {price_text}."
            if features:
                line += f" Includes {features}."
            lines.append(line)
    return "\n".join(lines)
