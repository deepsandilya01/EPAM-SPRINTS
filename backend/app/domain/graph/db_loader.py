"""Converts committed relational records into canonical graph payloads and NetworkX DiGraphs."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

import networkx as nx


def _record_to_dict(record: Any) -> Dict[str, Any]:
    """Convert a dictionary or ORM-like model object into a plain attribute dict."""
    if isinstance(record, Mapping):
        return {k: v for k, v in record.items() if k != "__row_number__"}

    if hasattr(record, "model_dump") and callable(record.model_dump):
        return dict(record.model_dump())

    if hasattr(record, "to_dict") and callable(record.to_dict):
        return dict(record.to_dict())

    raw = getattr(record, "__dict__", {})
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def _normalize_node_list(items: Iterable[Any], kind: str, id_keys: tuple[str, ...]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for item in items:
        rec = _record_to_dict(item)
        node_id = None
        for key in id_keys:
            val = rec.get(key)
            if val is not None and str(val).strip() != "":
                node_id = str(val).strip()
                break
        if not node_id:
            continue
        rec["id"] = node_id
        rec.setdefault("kind", kind)
        rec.setdefault("tier", kind)
        if kind == "supplier":
            rec.setdefault("supplier_id", node_id)
        elif kind == "part":
            rec.setdefault("part_id", node_id)
        elif kind == "product":
            rec.setdefault("product_id", node_id)
        elif kind == "order":
            rec.setdefault("order_id", node_id)
            _enrich_order_record(item, rec)
        if not rec.get("name"):
            rec["name"] = str(rec.get("label") or node_id)
        rec.setdefault("label", rec["name"])
        normalized.append(rec)
    return normalized


def _enrich_order_record(source: Any, rec: Dict[str, Any]) -> None:
    """Populate customer/product/quantity defaults when given a SQLAlchemy Order model."""
    customer_obj = getattr(source, "customer", None)
    if customer_obj is not None and not rec.get("customer"):
        rec["customer"] = getattr(customer_obj, "name", "") or ""
    lines = getattr(source, "lines", None)
    if lines:
        ordered_lines = sorted(lines, key=lambda ln: getattr(ln, "line_number", 1))
        first_line = ordered_lines[0]
        prod = getattr(first_line, "product", None)
        if prod is not None and not rec.get("product_id"):
            rec["product_id"] = getattr(prod, "product_code", "") or ""
        if not rec.get("quantity"):
            rec["quantity"] = sum(int(getattr(ln, "quantity", 0) or 0) for ln in ordered_lines) or 1
    if rec.get("deadline_date") and not rec.get("deadline"):
        deadline_val = rec["deadline_date"]
        rec["deadline"] = deadline_val.isoformat() if hasattr(deadline_val, "isoformat") else str(deadline_val)


def _resolve_edge_endpoint(
    source_obj: Any,
    rec: Mapping[str, Any],
    *keys: str,
    rel_attr: str | None = None,
    code_attr: str | None = None,
) -> str:
    """Resolve an edge source/target ID from flat dict keys or ORM relationships."""
    for key in keys:
        val = rec.get(key)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    if rel_attr and code_attr:
        rel_obj = getattr(source_obj, rel_attr, None)
        if rel_obj is not None:
            code_val = getattr(rel_obj, code_attr, None)
            if code_val is not None and str(code_val).strip() != "":
                return str(code_val).strip()
    return ""


def _normalize_and_filter_edges(
    edges: List[Dict[str, Any]],
    known_node_ids: set[str],
    *,
    relation: str,
    src_keys: tuple[str, ...],
    tgt_keys: tuple[str, ...],
) -> List[Dict[str, Any]]:
    """Normalize source/target/relation and keep edges whose endpoints exist."""
    kept: List[Dict[str, Any]] = []
    for edge in edges:
        src = _resolve_edge_endpoint(edge, edge, *src_keys)
        tgt = _resolve_edge_endpoint(edge, edge, *tgt_keys)
        if src and tgt and src in known_node_ids and tgt in known_node_ids:
            normalized = dict(edge)
            normalized["source"] = src
            normalized["target"] = tgt
            normalized.setdefault("relation", relation)
            kept.append(normalized)
    return kept


def _filter_edges_for_nodes(edges: List[Dict[str, Any]], known_node_ids: set[str]) -> List[Dict[str, Any]]:
    """Keep edges whose endpoints both exist in the committed node set."""
    return _normalize_and_filter_edges(
        edges,
        known_node_ids,
        relation="DEPENDS_ON",
        src_keys=(
            "source",
            "from_supplier",
            "from_part",
            "from_product",
            "supplier_code",
            "supplier_id",
            "material_code",
            "part_id",
            "product_code",
            "product_id",
        ),
        tgt_keys=(
            "target",
            "to_part",
            "to_product",
            "to_order",
            "material_code",
            "part_id",
            "product_code",
            "product_id",
            "order_code",
            "order_id",
        ),
    )


def records_to_raw_graph_dict(committed_data: Mapping[str, Any]) -> Dict[str, Any]:
    """
    Normalize either a canonical ``{"nodes": ..., "edges": ...}`` dictionary
    or flat relational entity collections into the schema expected by ``build_graph``.
    """
    if "nodes" in committed_data and "edges" in committed_data:
        nodes_block = committed_data["nodes"]
        edges_block = committed_data["edges"]
        if isinstance(nodes_block, Mapping) and isinstance(edges_block, Mapping):
            parts_block = (
                nodes_block.get("parts")
                if "parts" in nodes_block
                else nodes_block.get("materials", [])
            )
            suppliers = _normalize_node_list(
                nodes_block.get("suppliers", []),
                "supplier",
                ("supplier_code", "supplier_id", "id"),
            )
            parts = _normalize_node_list(
                parts_block or [],
                "part",
                ("material_code", "part_id", "material_id", "id"),
            )
            products = _normalize_node_list(
                nodes_block.get("products", []),
                "product",
                ("product_code", "product_id", "id"),
            )
            orders = _normalize_node_list(
                nodes_block.get("orders", []),
                "order",
                ("order_code", "order_id", "id"),
            )
            known_ids = {n["id"] for group in (suppliers, parts, products, orders) for n in group}
            return {
                "nodes": {
                    "suppliers": suppliers,
                    "parts": parts,
                    "products": products,
                    "orders": orders,
                },
                "edges": {
                    "supplies": _normalize_and_filter_edges(
                        [_record_to_dict(e) for e in edges_block.get("supplies", [])],
                        known_ids,
                        relation="SUPPLIES",
                        src_keys=("source", "from_supplier", "supplier_code", "supplier_id"),
                        tgt_keys=("target", "to_part", "material_code", "part_id", "material_id"),
                    ),
                    "used_in": _normalize_and_filter_edges(
                        [_record_to_dict(e) for e in edges_block.get("used_in", [])],
                        known_ids,
                        relation="USED_IN",
                        src_keys=("source", "from_part", "material_code", "part_id", "material_id"),
                        tgt_keys=("target", "to_product", "product_code", "product_id"),
                    ),
                    "fulfills": _normalize_and_filter_edges(
                        [_record_to_dict(e) for e in edges_block.get("fulfills", [])],
                        known_ids,
                        relation="FULFILLS",
                        src_keys=("source", "from_product", "product_code", "product_id"),
                        tgt_keys=("target", "to_order", "order_code", "order_id"),
                    ),
                },
            }

    suppliers = _normalize_node_list(
        committed_data.get("suppliers", []),
        "supplier",
        ("supplier_code", "supplier_id", "id"),
    )
    parts_raw = committed_data.get("parts") if "parts" in committed_data else committed_data.get("materials", [])
    parts = _normalize_node_list(
        parts_raw or [],
        "part",
        ("material_code", "part_id", "material_id", "id"),
    )
    products = _normalize_node_list(
        committed_data.get("products", []),
        "product",
        ("product_code", "product_id", "id"),
    )
    orders = _normalize_node_list(
        committed_data.get("orders", []),
        "order",
        ("order_code", "order_id", "id"),
    )

    supplies_raw = (
        committed_data.get("supplies")
        if "supplies" in committed_data
        else committed_data.get("supplier_materials", [])
    )
    supplies: List[Dict[str, Any]] = []
    for item in supplies_raw or []:
        rec = _record_to_dict(item)
        src = _resolve_edge_endpoint(
            item, rec, "source", "from_supplier", "supplier_code", "supplier_id",
            rel_attr="supplier", code_attr="supplier_code",
        )
        tgt = _resolve_edge_endpoint(
            item, rec, "target", "to_part", "material_code", "part_id", "material_id",
            rel_attr="material", code_attr="material_code",
        )
        if src and tgt:
            rec["source"] = src
            rec["target"] = tgt
            rec.setdefault("relation", "SUPPLIES")
            supplies.append(rec)

    if "used_in" in committed_data:
        used_in_raw = committed_data.get("used_in", [])
    elif "bom_items" in committed_data:
        used_in_raw = committed_data.get("bom_items", [])
    else:
        used_in_raw = committed_data.get("bom", [])
    used_in: List[Dict[str, Any]] = []
    for item in used_in_raw or []:
        rec = _record_to_dict(item)
        src = _resolve_edge_endpoint(
            item, rec, "source", "from_part", "material_code", "part_id", "material_id",
            rel_attr="material", code_attr="material_code",
        )
        tgt = _resolve_edge_endpoint(
            item, rec, "target", "to_product", "product_code", "product_id",
            rel_attr="product", code_attr="product_code",
        )
        if not tgt and getattr(item, "bom", None) is not None:
            bom_prod = getattr(item.bom, "product", None)
            if bom_prod is not None:
                tgt = str(getattr(bom_prod, "product_code", "") or "").strip()
        if src and tgt:
            rec["source"] = src
            rec["target"] = tgt
            rec.setdefault("relation", "USED_IN")
            used_in.append(rec)

    fulfills_raw = (
        committed_data.get("fulfills")
        if "fulfills" in committed_data
        else committed_data.get("order_lines", [])
    )
    fulfills: List[Dict[str, Any]] = []
    if fulfills_raw:
        for item in fulfills_raw:
            rec = _record_to_dict(item)
            src = _resolve_edge_endpoint(
                item, rec, "source", "from_product", "product_code", "product_id",
                rel_attr="product", code_attr="product_code",
            )
            tgt = _resolve_edge_endpoint(
                item, rec, "target", "to_order", "order_code", "order_id",
                rel_attr="order", code_attr="order_code",
            )
            if src and tgt:
                rec["source"] = src
                rec["target"] = tgt
                rec.setdefault("relation", "FULFILLS")
                fulfills.append(rec)
    else:
        for order in orders:
            pid = order.get("product_code") or order.get("product_id")
            oid = order.get("id") or order.get("order_code") or order.get("order_id")
            if pid and oid:
                fulfills.append(
                    {
                        "relation": "FULFILLS",
                        "source": str(pid).strip(),
                        "target": str(oid).strip(),
                        "from_product": str(pid).strip(),
                        "to_order": str(oid).strip(),
                    }
                )

    known_ids = {n["id"] for group in (suppliers, parts, products, orders) for n in group}
    return {
        "nodes": {
            "suppliers": suppliers,
            "parts": parts,
            "products": products,
            "orders": orders,
        },
        "edges": {
            "supplies": _filter_edges_for_nodes(supplies, known_ids),
            "used_in": _filter_edges_for_nodes(used_in, known_ids),
            "fulfills": _filter_edges_for_nodes(fulfills, known_ids),
        },
    }


def load_graph_from_committed_records(committed_data: Mapping[str, Any]) -> nx.DiGraph:
    """Build a NetworkX DiGraph from committed relational entities or canonical graph dicts."""
    from backend.app.domain.graph.builder import build_graph

    raw_payload = records_to_raw_graph_dict(committed_data)
    return build_graph(raw_payload)


__all__ = [
    "load_graph_from_committed_records",
    "records_to_raw_graph_dict",
]
