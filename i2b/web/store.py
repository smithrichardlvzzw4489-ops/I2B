from __future__ import annotations

import html
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def connect(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(db_path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def decode_public_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Decode HTML entities in user-visible strings (e.g. Q&amp;A → Q&A)."""
    if not isinstance(payload, dict):
        return {}
    d = dict(payload)
    for k in ("title", "name", "summary", "one_liner", "recommended_probe", "rationale", "competitor_notes"):
        v = d.get(k)
        if isinstance(v, str):
            d[k] = html.unescape(v)
    for key in ("key_assumptions", "kill_signals"):
        xs = d.get(key)
        if isinstance(xs, list):
            d[key] = [html.unescape(str(x)) if isinstance(x, str) else x for x in xs]
        else:
            d[key] = []
    kw = d.get("aso_seed_keywords")
    if isinstance(kw, list):
        d["aso_seed_keywords"] = [html.unescape(str(x)) if isinstance(x, str) else x for x in kw]
    else:
        d["aso_seed_keywords"] = []
    ev_keys = ("leading_evidence", "lagging_evidence")
    for ek in ev_keys:
        xs = d.get(ek)
        if isinstance(xs, list):
            d[ek] = [str(x) for x in xs]
        else:
            d[ek] = []
    sc = d.get("scores")
    if not isinstance(sc, dict):
        d["scores"] = {}
    else:
        cleaned: dict[str, float] = {}
        for kk, vv in sc.items():
            try:
                cleaned[str(kk)] = float(vv)
            except (TypeError, ValueError):
                continue
        d["scores"] = cleaned
    return d


@dataclass(frozen=True)
class Counts:
    trend_cards: int
    opportunities: int
    raw_signals: int
    runs: int


def db_counts(con: sqlite3.Connection) -> Counts:
    tc = int(con.execute("select count(*) c from trend_cards").fetchone()["c"])
    op = int(con.execute("select count(*) c from opportunities").fetchone()["c"])
    rs = int(con.execute("select count(*) c from raw_signals").fetchone()["c"])
    rn = int(con.execute("select count(*) c from runs").fetchone()["c"])
    return Counts(trend_cards=tc, opportunities=op, raw_signals=rs, runs=rn)


def list_runs(con: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    rows = con.execute(
        "select run_id, started_at, finished_at, counts_json from runs order by started_at desc limit ?",
        (limit,),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            counts = json.loads(r["counts_json"])
        except Exception:
            counts = {}
        if not isinstance(counts, dict):
            counts = {}
        out.append(
            {
                "started_at": r["started_at"],
                "finished_at": r["finished_at"],
                "counts": counts,
            }
        )
    return out


def list_trend_cards(con: sqlite3.Connection, *, limit: int = 50, q: str | None = None) -> list[dict[str, Any]]:
    if q:
        like = f"%{q.strip().lower()}%"
        rows = con.execute(
            """
            select rowid, total_score, payload_json
            from trend_cards
            where lower(payload_json) like ?
            order by total_score desc
            limit ?
            """,
            (like, limit),
        ).fetchall()
    else:
        rows = con.execute(
            "select rowid, total_score, payload_json from trend_cards order by total_score desc limit ?",
            (limit,),
        ).fetchall()
    items: list[dict[str, Any]] = []
    for r in rows:
        payload = decode_public_payload(_json_object(str(r["payload_json"] or "")))
        items.append({"rowid": int(r["rowid"]), "total_score": _float_sql(r["total_score"]), "payload": payload})
    return items


def get_trend_card_for_public(con: sqlite3.Connection, ref: str) -> dict[str, Any] | None:
    """
    Public routes use numeric SQLite rowid only.
    Legacy `tc:...` links still resolve for old bookmarks but should not be linked from UI.
    """
    if ref.isdigit():
        r = con.execute(
            "select rowid, total_score, payload_json from trend_cards where rowid = ? limit 1",
            (int(ref),),
        ).fetchone()
    elif ref.startswith("tc:"):
        r = con.execute(
            "select rowid, total_score, payload_json from trend_cards where id = ? limit 1",
            (ref,),
        ).fetchone()
    else:
        return None
    if not r:
        return None
    return {
        "rowid": int(r["rowid"]),
        "total_score": _float_sql(r["total_score"]),
        "payload": decode_public_payload(_json_object(str(r["payload_json"] or ""))),
    }


def list_opportunities_for_trend_rowid(con: sqlite3.Connection, trend_rowid: int, *, limit: int = 12) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select o.rowid as orowid, o.total_score, o.payload_json
        from opportunities o
        join trend_cards t on t.id = o.trend_card_id
        where t.rowid = ?
        order by o.total_score desc
        limit ?
        """,
        (trend_rowid, limit),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "rowid": int(r["orowid"]),
                "total_score": _float_sql(r["total_score"]),
                "payload": decode_public_payload(_json_object(str(r["payload_json"] or ""))),
            }
        )
    return out


def _json_object(text: str) -> dict[str, Any]:
    if not (text or "").strip():
        return {}
    try:
        v = json.loads(text)
    except Exception:
        return {}
    return v if isinstance(v, dict) else {}


def _float_sql(v: Any) -> float:
    if v is None:
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _float_sql_opt(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def get_opportunity_for_public(con: sqlite3.Connection, ref: str) -> dict[str, Any] | None:
    sql = """
        select
          o.rowid as orowid,
          o.id as oid,
          o.trend_card_id,
          o.created_at as ocreated,
          o.total_score as ototal,
          o.payload_json as opayload_raw,
          (select rowid from trend_cards where id = o.trend_card_id) as trend_rowid,
          (select id from trend_cards where id = o.trend_card_id) as tid,
          (select created_at from trend_cards where id = o.trend_card_id) as tcreated,
          (select total_score from trend_cards where id = o.trend_card_id) as ttotal,
          (select payload_json from trend_cards where id = o.trend_card_id) as tpayload_raw
        from opportunities o
        where {where}
        limit 1
    """
    if ref.isdigit():
        r = con.execute(sql.format(where="o.rowid = ?"), (int(ref),)).fetchone()
    elif ref.startswith("op:"):
        r = con.execute(sql.format(where="o.id = ?"), (ref,)).fetchone()
    else:
        return None
    if not r:
        return None
    raw_o = str(r["opayload_raw"] or "")
    raw_tp = r["tpayload_raw"]
    raw_tp_s = str(raw_tp) if raw_tp is not None else ""
    tp = decode_public_payload(_json_object(raw_tp_s))
    summary = str(tp.get("summary") or "")
    preview = summary[:520] + ("…" if len(summary) > 520 else "")
    op_obj = _json_object(raw_o)
    return {
        "rowid": int(r["orowid"]),
        "total_score": _float_sql(r["ototal"]),
        "payload": decode_public_payload(op_obj),
        "opportunity_record": {
            "rowid": int(r["orowid"]),
            "id": str(r["oid"]),
            "trend_card_id": str(r["trend_card_id"] or ""),
            "created_at": str(r["ocreated"] or ""),
            "total_score": _float_sql(r["ototal"]),
        },
        "raw_opportunity_payload_json": raw_o,
        "trend_rowid": int(r["trend_rowid"]) if r["trend_rowid"] is not None else None,
        "trend_record": (
            {
                "rowid": int(r["trend_rowid"]),
                "id": str(r["tid"] or ""),
                "created_at": str(r["tcreated"] or ""),
                "total_score": _float_sql_opt(r["ttotal"]),
            }
            if r["trend_rowid"] is not None
            else None
        ),
        "raw_trend_payload_json": (raw_tp_s if r["trend_rowid"] is not None else None),
        "trend_title": str(tp.get("title") or ""),
        "trend_summary_preview": preview,
        "trend_total_score": _float_sql_opt(r["ttotal"]),
    }


def list_opportunities(con: sqlite3.Connection, *, limit: int = 50) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        select o.rowid as orowid, o.total_score, o.payload_json,
               (select rowid from trend_cards where id = o.trend_card_id) as trend_rowid
        from opportunities o
        order by o.total_score desc
        limit ?
        """,
        (limit,),
    ).fetchall()
    items: list[dict[str, Any]] = []
    for r in rows:
        items.append(
            {
                "rowid": int(r["orowid"]),
                "trend_rowid": int(r["trend_rowid"]) if r["trend_rowid"] is not None else None,
                "total_score": _float_sql(r["total_score"]),
                "payload": decode_public_payload(_json_object(str(r["payload_json"] or ""))),
            }
        )
    return items
