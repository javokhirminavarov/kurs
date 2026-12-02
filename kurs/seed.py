import json

from .adapters import SOURCES
from .config import ROOT
from .db import connect, jb


def policy(source, synthetic=False):
    return dict(kind="reference" if source == "cbu" else "commercial",
                product="retail_exchange_office", geography="bank_publication",
                product_approved=synthetic, unit_approved=synthetic, geography_approved=synthetic,
                distribution="synthetic_only" if synthetic else "reference_only" if source == "cbu" else "research_only",
                hold_reviews=True, ttl_seconds={"kapitalbank": 900, "ofb": 1800, "infinbank": 1200, "cbu": 21600}.get(source, 900),
                poll_seconds={"kapitalbank": 300, "ofb": 600, "infinbank": 600, "cbu": 3600}.get(source, 300),
                require_current_date=source == "ofb", calendar_zone="Asia/Tashkent",
                calendar_zone_basis="comparison calendar policy, not verified source timestamp timezone")


def seed(dsn=None, *, synthetic=False):
    inventory = json.loads((ROOT / "research/source-inventory.json").read_text(encoding="utf-8"))
    with connect(dsn) as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(700002)")
        for bank in inventory:
            conn.execute("INSERT INTO banks(id,name,registry) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                         (bank["bank_id"], bank["official_name"], jb(bank)))
        sources = dict(SOURCES)
        if synthetic:
            for name in ("synthetic-a", "synthetic-b", "synthetic-c"):
                conn.execute("INSERT INTO banks(id,name,registry,synthetic) VALUES (%s,%s,'{}',true) ON CONFLICT DO NOTHING",
                             (name, "SYNTHETIC demonstration bank " + name[-1]))
                sources[name] = (name, "https://example.invalid/" + name)
        for source, (bank, url) in sources.items():
            is_synthetic = source.startswith("synthetic-")
            conn.execute("INSERT INTO sources(id,bank_id,url,kind,synthetic) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                         (source, bank, url, "reference" if source == "cbu" else "commercial", is_synthetic))
            conn.execute("""INSERT INTO source_policies(source_id,version,decision_reason,rules)
                         VALUES (%s,'initial-v1',%s,%s) ON CONFLICT DO NOTHING""",
                         (source, "Synthetic demonstration only" if is_synthetic else "Research evidence; unresolved public/product/unit/scope decisions. CBU reference separate.",
                          jb(policy(source, is_synthetic))))
            conn.execute("""UPDATE sources SET active_policy_id=(SELECT id FROM source_policies WHERE source_id=%s AND version='initial-v1')
                         WHERE id=%s AND active_policy_id IS NULL""", (source, source))
