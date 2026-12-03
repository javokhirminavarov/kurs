"""Import published branch evidence without inventing verification or pins."""
import hashlib
import json

from .config import ROOT
from .db import connect, jb
from .domain import digest
from .ingest import save_body

CAPTURES = {"cbu-69": "branches-69", "cbu-81": "branches-81-json", "cbu-75": "branches-75"}
CITY_ALIASES = {"tashkent": "tashkent", "toshkent": "tashkent", "ташкент": "tashkent"}


def city_key(value):
    return CITY_ALIASES.get(value.casefold().strip(), value.casefold().strip()) if value else None


def import_branches(dsn=None):
    rows = json.loads((ROOT / "research/branch-samples.json").read_text(encoding="utf-8"))
    count = 0
    with connect(dsn) as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(700004)")
        provenance = {}
        for bank, key in CAPTURES.items():
            folder = ROOT / "research/evidence/discovery"
            meta = json.loads((folder / f"{key}.meta.json").read_text(encoding="utf-8"))
            body = (folder / f"{key}.body").read_bytes()
            if hashlib.sha256(body).hexdigest() != meta["sha256"]:
                raise ValueError("branch capture hash mismatch")
            provenance[bank] = (meta, save_body(conn, body))
        for row in rows:
            bank = row["bank_id"]
            meta, body_hash = provenance[bank]
            city = row["city"]["name"] if isinstance(row["city"], dict) else row["city"]
            # Initial Kapital subset only. OFB/Infin uncertainties remain visible.
            if bank == "cbu-69" and city_key(city) != "tashkent":
                continue
            source_id = row["branch_id"]
            identity_basis = "source_uuid" if source_id else "derived_name_address; requires reconciliation on source edits"
            identity = source_id or digest([bank, row["name"].strip(), row["address"].strip()])
            branch_id = bank + ":" + identity
            flags = list(row.get("review_flags", []))
            if bank == "cbu-81":
                flags += ["category_and_fx_service_unverified", "extra_hours_weekday_unknown"]
            if "\ufffd" in json.dumps(row, ensure_ascii=False):
                flags.append("captured_text_encoding_loss")
            if source_id is None:
                flags.append("source_stable_id_missing")
            payload = dict(name=row["name"], address=row["address"], published_city=row["city"],
                           published_coordinates=dict(latitude=row["latitude"], longitude=row["longitude"]),
                           location_review_status="candidate_pending_review" if row["latitude"] is not None else "coordinates_missing",
                           fx_service_evidence=dict(published=row["exchange_service_published"], raw=row.get("services_raw"),
                                                    basis="exchange_office_directory" if bank == "cbu-75" else "source_service_or_category"),
                           ordinary_weekly_hours=row.get("schedule", row.get("schedule_raw")),
                           holiday_exceptions=None, opening_status=None, phone=row["phone"],
                           stock=None, verified_branch_quote=None, quote_scope="bank_publication_only",
                           review_flags=flags, public_distribution="research_only",
                           provenance=dict(source_url=meta["url"], body_hash=body_hash, retrieved_at=meta["retrieved_at"],
                                           extractor_version="research-branches/core-1.0", original_record=row))
            fingerprint = digest(payload)
            conn.execute("INSERT INTO branches(id,bank_id,source_branch_id,identity_basis,city_id) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                         (branch_id, bank, source_id, identity_basis, city_key(city)))
            conn.execute("""INSERT INTO branch_revisions(branch_id,fingerprint,source_url,body_hash,retrieved_at,payload)
                         VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                         (branch_id, fingerprint, meta["url"], body_hash, meta["retrieved_at"], jb(payload)))
            conn.execute("UPDATE branches SET current_revision_id=(SELECT id FROM branch_revisions WHERE branch_id=%s AND fingerprint=%s) WHERE id=%s", (branch_id, fingerprint, branch_id))
            count += 1
    return count


def list_branches(dsn=None, city=None, bank=None, *, public_only=False):
    from .branch_directories import city_name
    normalized_city = city_name(city) if public_only else city_key(city)
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT b.id,b.bank_id,k.name AS bank_name,b.source_branch_id,b.identity_basis,b.city_id,r.payload
                             FROM branches b JOIN banks k ON k.id=b.bank_id JOIN branch_revisions r ON r.id=b.current_revision_id
                             WHERE (%s::text IS NULL OR b.city_id=%s) AND (%s::text IS NULL OR b.bank_id=%s)
                             AND (NOT %s OR r.payload->>'public_distribution'='official_directory')
                             ORDER BY b.bank_id,b.id""", (city, normalized_city, bank, bank, public_only)).fetchall()
    result = [({k: v for k, v in r.items() if k != "payload"} | r["payload"]) for r in rows]
    if public_only:
        for r in result:
            r['provenance'] = {k: r['provenance'][k] for k in ('source_url', 'retrieved_at')}
    return result
