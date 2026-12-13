"""
Project: RE:Flow
Sprint: 3
File: backend/app/domain/graph/db_loader.py

Primary Owner: Aadee
Role: Data Validation & NetworkX Graph Integration (IMP-11)

Purpose:
Converts committed relational records (plain dictionaries or ORM-like objects)
into canonical graph payloads and constructs validated NetworkX DiGraphs.
"""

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
        if not rec.get("name"):
            rec["name"] = str(rec.get("label") or node_id)
        rec.setdefault("label", rec["name"])
        normalized.append(rec)
    return normalized


def _filter_edges_for_nodes(edges: List[Dict[str, Any]], known_node_ids: set[str]) -> List[Dict[str, Any]]:
    """Keep edges whose endpoints both exist in the committed node set."""
    kept: List[Dict[str, Any]] = []
    for edge in edges:
        src = edge.get("source") or edge.get("from_supplier") or edge.get("from_part") or edge.get("from_product")
        tgt = edge.get("target") or edge.get("to_part") or edge.get("to_product") or edge.get("to_order")
        if src and tgt and str(src).strip() in known_node_ids and str(tgt).strip() in known_node_ids:
            kept.append(edge)
    return kept


def records_to_raw_graph_dict(committed_data: Mapping[str, Any]) -> Dict[str, Any]:
    """
    Normalize either a canonical ``{"nodes": ..., "edges": ...}`` dictionary
    or flat relational entity collections into the schema expected by ``build_graph``.
    """
    if "nodes" in committed_data and "edges" in committed_data:
        nodes_block = committed_data["nodes"]
        edges_block = committed_data["edges"]
        if isinstance(nodes_block, Mapping) and isinstance(edges_block, Mapping):
            suppliers = _normalize_node_list(nodes_block.get("suppliers", []), "supplier", ("id", "supplier_id"))
            parts = _normalize_node_list(nodes_block.get("parts", []), "part", ("id", "part_id", "material_id"))
            products = _normalize_node_list(nodes_block.get("products", []), "product", ("id", "product_id"))
            orders = _normalize_node_list(nodes_block.get("orders", []), "order", ("id", "order_id"))
            known_ids = {n["id"] for group in (suppliers, parts, products, orders) for n in group}
            return {
                "nodes": {
                    "suppliers": suppliers,
                    "parts": parts,
                    "products": products,
                    "orders": orders,
                },
                "edges": {
                    "supplies": _filter_edges_for_nodes([_record_to_dict(e) for e in edges_block.get("supplies", [])], known_ids),
                    "used_in": _filter_edges_for_nodes([_record_to_dict(e) for e in edges_block.get("used_in", [])], known_ids),
                    "fulfills": _filter_edges_for_nodes([_record_to_dict(e) for e in edges_block.get("fulfills", [])], known_ids),
                },
            }

    suppliers = _normalize_node_list(committed_data.get("suppliers", []), "supplier", ("supplier_id", "id"))
    parts_raw = committed_data.get("parts") if "parts" in committed_data else committed_data.get("materials", [])
    parts = _normalize_node_list(parts_raw or [], "part", ("part_id", "material_id", "id"))
    products = _normalize_node_list(committed_data.get("products", []), "product", ("product_id", "id"))
    orders = _normalize_node_list(committed_data.get("orders", []), "order", ("order_id", "id"))

    supplies: List[Dict[str, Any]] = []
    for item in committed_data.get("supplies", []):
        rec = _record_to_dict(item)
        src = rec.get("source") or rec.get("from_supplier") or rec.get("supplier_id")
        tgt = rec.get("target") or rec.get("to_part") or rec.get("part_id")
        if src and tgt:
            rec["source"] = str(src).strip()
            rec["target"] = str(tgt).strip()
            rec.setdefault("relation", "SUPPLIES")
            supplies.append(rec)

    used_in_raw = committed_data.get("used_in") if "used_in" in committed_data else committed_data.get("bom", [])
    used_in: List[Dict[str, Any]] = []
    for item in used_in_raw or []:
        rec = _record_to_dict(item)
        src = rec.get("source") or rec.get("from_part") or rec.get("part_id")
        tgt = rec.get("target") or rec.get("to_product") or rec.get("product_id")
        if src and tgt:
            rec["source"] = str(src).strip()
            rec["target"] = str(tgt).strip()
            rec.setdefault("relation", "USED_IN")
            used_in.append(rec)

    fulfills_raw = committed_data.get("fulfills", [])
    fulfills: List[Dict[str, Any]] = []
    if fulfills_raw:
        for item in fulfills_raw:
            rec = _record_to_dict(item)
            src = rec.get("source") or rec.get("from_product") or rec.get("product_id")
            tgt = rec.get("target") or rec.get("to_order") or rec.get("order_id")
            if src and tgt:
                rec["source"] = str(src).strip()
                rec["target"] = str(tgt).strip()
                rec.setdefault("relation", "FULFILLS")
                fulfills.append(rec)
    else:
        for order in orders:
            pid = order.get("product_id")
            oid = order.get("id") or order.get("order_id")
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
