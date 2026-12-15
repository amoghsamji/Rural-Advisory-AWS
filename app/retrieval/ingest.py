"""
Deterministic Ingestion Pipeline for Authoritative Government & Institutional Documents.
Extracts semantic text chunks from physical source PDFs, preserves page numbers and table semantics,
attaches cryptographic provenance hashes, computes FastEmbed dense vectors, and indexes into Qdrant.
"""
import os
import json
import logging
from typing import List, Dict, Any, Optional
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
from fastembed import TextEmbedding
from app.retrieval.models import RetrievedEvidence

logger = logging.getLogger("retrieval_ingest")

COLLECTION_NAME = "authoritative_knowledge"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
VECTOR_DIMENSION = 384

# Scheme code -> rule file in data/processed/schemes (the same files the finance engine reads)
SCHEME_RULE_FILES = {
    "NSFDC": "nsfdc_rules.json",
    "NBCFDC": "nbcfdc_rules.json",
    "NSTFDC": "nstfdc_rules.json",
    "PMEGP": "pmegp_rules.json",
    "MUDRA": "pmmy_pib_2024_rules.json",
}

class IngestionPipeline:
    """
    Deterministic document ingestion and vector indexing pipeline.
    """
    def __init__(self, data_root: Optional[str] = None, qdrant_path: Optional[str] = None, qdrant_url: Optional[str] = None):
        if data_root is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            self.data_root = os.path.join(base_dir, "data")
        else:
            self.data_root = data_root

        if qdrant_path is None:
            self.qdrant_path = os.path.join(self.data_root, "qdrant_db")
        else:
            self.qdrant_path = qdrant_path

        # Index into the same Qdrant the retrieval service reads from (Docker/server when QDRANT_URL is set)
        if qdrant_url is None:
            from app.config import settings
            qdrant_url = settings.QDRANT_URL
        self.qdrant_url = qdrant_url

        self.manifest_path = os.path.join(self.data_root, "manifests", "sources_manifest.json")
        self.embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL_NAME)

    def load_manifest(self) -> Dict[str, Any]:
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _nabard_chunks(self, source: Dict[str, Any]) -> List[Dict[str, Any]]:
        from app.finance.formatting import format_inr
        path = os.path.join(self.data_root, "processed", "nabard", "karnataka_benchmarks.json")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        out: List[Dict[str, Any]] = []
        for b in data.get("benchmarks", []):
            lines = [
                f"NABARD Karnataka Unit Cost 2026-27: {b['activity']} - {b['sub_activity']}.",
                f"Approved by the State Level Unit Cost Committee (SLUCC) on 29 May 2026. "
                f"The booklet says unit costs are indicative and financing institutions may modify them.",
                f"Total unit cost: {format_inr(b['total_cost'])} (as printed in the booklet, rounded off).",
            ]
            items = b.get("cost_breakdown") or []
            if items:
                lines.append(f"Cost breakdown (page {b['source_page']}, {b.get('table_reference') or b.get('chapter')}):")
                lines += [f"- {i['item_name']}: " + (format_inr(i["amount"]) if i["amount"] else "own (not costed in the booklet)")
                          for i in items]
            terms = [t for t in (b.get("repayment_period"), b.get("grace_period")) if t and t != "None specified"]
            if terms:
                lines.append("Repayment period: " + "; grace period ".join(terms) + ".")
            lines.append(f"Source: {b.get('chapter') or 'NABARD Karnataka Unit Cost Booklet 2026-27'}, page {b['source_page']}.")
            out.append({
                "chunk_id": f"{b['benchmark_id']}_P{b['source_page']}",
                "source_id": "NABARD_KA_UC_BOOKLET_2026_27",
                "source_title": "Unit Cost of Investments in Agriculture & Allied Activities 2026-27",
                "source_organization": "NABARD (Karnataka Regional Office)",
                "source_page": b["source_page"],
                "publication_year": 2026,
                "source_type": "NABARD_UNIT_COST",
                "verification_status": "VERIFIED_OFFICIAL",
                "document_hash": source.get("sha256", ""),
                "activity": b["activity"],
                "scheme": None,
                "text": "\n".join(lines),
            })
        return out

    # ------------------------------------------------------------------
    # Scheme rule chunks
    # ------------------------------------------------------------------
    @staticmethod
    def _rule_value_text(rule: Dict[str, Any]) -> Optional[str]:
        from app.finance.formatting import format_inr
        v, unit, param = rule.get("value"), rule.get("unit"), rule.get("parameter", "")
        if isinstance(v, list) and v and isinstance(v[0], dict):
            parts, prev = [], None
            for slab in v:
                key = "cost" if "max_cost" in slab else "loan"
                cap = slab.get("max_cost", slab.get("max_loan"))
                span = f"{key} up to {format_inr(cap)}" if cap else f"{key} above {format_inr(prev)}"
                parts.append(f"{span}: {slab['pct']:g}%")
                prev = cap
            return "; ".join(parts)
        if isinstance(v, list):
            return ", ".join(str(x).replace("_", " ").title() for x in v)
        if isinstance(v, str):
            return None  # the rule's conditions text already says it in words
        if unit == "INR" or (unit is None and any(k in param for k in ("INCOME", "COST", "LOAN"))):
            return format_inr(v)
        if unit in ("PERCENT", "PERCENTAGE_OF_PROJECT_COST"):
            return f"{v:g}%"
        if unit == "PERCENT_PA":
            return f"{v:g}% a year"
        if unit == "MONTHS":
            return f"{v:g} months"
        if unit == "YEARS":
            return f"{v:g} years"
        return f"{v:g}" if isinstance(v, (int, float)) else str(v)

    @classmethod
    def _rule_line(cls, rule: Dict[str, Any]) -> str:
        label = rule.get("parameter", "").replace("_", " ").capitalize()
        scope = [str(rule[k]).replace("_", " ").lower() for k in ("area", "sector") if rule.get(k)]
        if rule.get("category"):
            scope.append(f"{str(rule['category']).split(' (')[0].lower()} category")
        if scope:
            label += f" ({', '.join(scope)})"
        value = cls._rule_value_text(rule)
        line = f"- {label}: {value}. {rule.get('conditions', '')}" if value else f"- {label}: {rule.get('conditions', '')}"
        if rule.get("verification_status") == "CONFLICTING":
            line += " [Official pages disagree on this figure: confirm it at the office.]"
        return line.rstrip()

    def _scheme_chunks(self, scheme: str, filename: str, sources_by_id: Dict[str, Any]) -> List[Dict[str, Any]]:
        import re
        path = os.path.join(self.data_root, "processed", "schemes", filename)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        ver = data.get("verification", {})
        authority = data.get("issuing_authority") or data.get("issuing_ministry", "")
        year = int(ver["source_dated"][:4]) if ver.get("source_dated") else None

        # Group rules by source, and split a source with many rules by top-level section.
        groups: Dict[Any, List[Dict[str, Any]]] = {}
        for rule in data.get("rules", []):
            groups.setdefault(rule.get("source_id") or data["source_id"], []).append(rule)
        split: Dict[Any, List[Dict[str, Any]]] = {}
        for sid, rules in groups.items():
            if len(rules) <= 8:
                split[(sid, None)] = rules
                continue
            for rule in rules:
                sec = rule.get("section", "")
                m = re.match(r"(Para \d+)", sec)
                split.setdefault((sid, m.group(1) if m else sec), []).append(rule)

        out: List[Dict[str, Any]] = []
        for (sid, section), rules in split.items():
            src = sources_by_id.get(sid, {})
            pages = sorted({r["source_page"] for r in rules if r.get("source_page")})
            where = section or src.get("title", "")
            if pages:
                where += f", page{'s' if len(pages) > 1 else ''} {', '.join(str(p) for p in pages)}"
            lines = [f"{data['scheme_name']}: {where}.",
                     f"Issued by {authority}. Official source: {src.get('title', sid)}"
                     + (f" ({src['source_url']})" if src.get("source_url") else "") + "."]
            if ver.get("source_dated_note"):
                lines.append(f"Source date: {ver['source_dated_note']}.")
            if data.get("channel"):
                lines.append(f"Apply through: {data['channel']}.")
            lines += [self._rule_line(r) for r in rules]
            if ver.get("valid_until"):
                lines.append(f"Validity: {ver.get('validity_note') or 'valid until ' + ver['valid_until']}")
            lines.append(f"Terms as checked on {ver.get('last_verified_on', 'the date of extraction')}; "
                         "confirm the current terms at the office before applying.")
            slug = re.sub(r"[^A-Z0-9]+", "_", (section or "ALL").upper()).strip("_")
            out.append({
                "chunk_id": f"{scheme}_{sid}_{slug}",
                "source_id": sid,
                "source_title": src.get("title", data["scheme_name"]),
                "source_organization": src.get("organization", authority),
                "source_page": pages[0] if pages else 0,
                "publication_year": year,
                "source_type": "GOVERNMENT_SCHEME_RULE",
                "verification_status": "VERIFIED_OFFICIAL",
                "document_hash": src.get("sha256", ""),
                "source_url": src.get("source_url"),
                "activity": None,
                "scheme": scheme,
                "text": "\n".join(lines),
            })
        return out

    def _aidis_chunks(self, source: Dict[str, Any]) -> List[Dict[str, Any]]:
        from app.finance.formatting import format_inr
        path = os.path.join(self.data_root, "processed", "aidis", "credit_statistics.json")
        with open(path, "r", encoding="utf-8") as f:
            stats = {s["statistic_id"]: s for s in json.load(f)["statistics"]}

        def v(key: str) -> str:
            s = stats[key]
            return format_inr(s["value"]) if s["unit"] == "INR" else f"{s['value']:.1f}%"  # as printed

        brackets = [s for s in stats.values() if s["indicator"] == "NON_INSTITUTIONAL_DEBT_ROI_SHARE_PCT"]
        twenty_plus = round(sum(s["value"] for s in brackets if not s["interest_rate_bracket"].startswith("NIL")), 1)
        bodies = [
            ("AIDIS_KA_RURAL_INDEBTEDNESS_P92_P94", 92,
             "AIDIS 2019 (NSS Report No. 588), rural Karnataka, debt as on 30 June 2018:\n"
             f"- Incidence of indebtedness, i.e. households in debt (Statement 7, page 92): all rural households {v('AIDIS_KA_RURAL_IOI_ALL')}, "
             f"cultivator households {v('AIDIS_KA_RURAL_IOI_CULTIVATOR')}, non-cultivator households "
             f"{v('AIDIS_KA_RURAL_IOI_NON_CULTIVATOR')}.\n"
             f"- Share of outstanding cash debt (Statement 8, page 94): institutional agencies "
             f"{v('AIDIS_KA_RURAL_DEBT_SHARE_INSTITUTIONAL')}, non-institutional agencies "
             f"{v('AIDIS_KA_RURAL_DEBT_SHARE_NON_INSTITUTIONAL')}."),
            ("AIDIS_KA_INFORMAL_INTEREST_RATES_P97", 97,
             "AIDIS 2019 (NSS Report No. 588), rural Karnataka: non-institutional debt by interest rate "
             "(Statement 10, page 97):\n"
             + "\n".join(f"- {s['interest_rate_bracket'].lower()}: {s['value']:g}% of non-institutional debt" for s in brackets)
             + f"\nTogether, {twenty_plus:g}% of non-institutional debt in rural Karnataka carried 20% a year or more."),
            ("AIDIS_ALL_INDIA_RURAL_CREDIT_STATISTICS_P16_P94", 92,
             "AIDIS 2019 (NSS Report No. 588), rural India, debt as on 30 June 2018:\n"
             f"- Incidence of indebtedness, i.e. households in debt (Statement 7, page 92): all rural households {v('AIDIS_ALL_INDIA_RURAL_IOI_ALL')}, "
             f"cultivator households {v('AIDIS_ALL_INDIA_RURAL_IOI_CULTIVATOR')}, non-cultivator households "
             f"{v('AIDIS_ALL_INDIA_RURAL_IOI_NON_CULTIVATOR')}.\n"
             f"- Share of outstanding cash debt (Statement 8, page 94): institutional agencies "
             f"{v('AIDIS_ALL_INDIA_RURAL_DEBT_SHARE_INSTITUTIONAL')}, non-institutional agencies "
             f"{v('AIDIS_ALL_INDIA_RURAL_DEBT_SHARE_NON_INSTITUTIONAL')}.\n"
             f"- Average debt per rural household (page 16): {v('AIDIS_ALL_INDIA_RURAL_AOD_PER_HOUSEHOLD')}.\n"
             f"- Debt-asset ratio of rural households (page 18): {v('AIDIS_ALL_INDIA_RURAL_DAR_PCT')}."),
        ]
        note = "\nThese are survey averages for context only; they never decide anyone's loan size or interest rate."
        return [{
            "chunk_id": cid,
            "source_id": "AIDIS_NSS_77_REPORT_588",
            "source_title": "NSS Report No. 588: All India Debt & Investment Survey - 2019",
            "source_organization": "National Statistical Office (NSO), MoSPI",
            "source_page": page,
            "publication_year": 2021,
            "source_type": "STATISTICAL_SURVEY_REPORT",
            "verification_status": "VERIFIED_OFFICIAL",
            "document_hash": source.get("sha256", ""),
            "source_url": source.get("source_url"),
            "activity": None,
            "scheme": None,
            "text": body + note,
        } for cid, page, body in bodies]

    def _samadhan_chunks(self, source: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Figures from a private 2020 project report. Marked NON_GOVERNMENT_REFERENCE, so retrieval never serves them."""
        base = {
            "source_id": "SAMADHAN_FLOUR_MILL_PROJECT_PROFILE",
            "source_title": source.get("title", "Project Report of Flour Mill (Atta, Maida, Sooji, Chokar)"),
            "source_organization": source.get("organization", "Udyami / Project SAMADHAN (not a government body)"),
            "publication_year": 2020,
            "source_type": "NON_GOVERNMENT_PROJECT_REPORT",
            "verification_status": "NON_GOVERNMENT_REFERENCE",
            "cost_nature": "HISTORICAL_BENCHMARK_2020",
            "document_hash": source.get("sha256", ""),
            "source_url": source.get("source_url"),
            "activity": "Mini Flour Mill",
            "scheme": None,
        }
        notice = ("Non-government model project report (2020, project-report service; its own disclaimer says it is "
                  "advisory and drawn from internet sources). 2020 prices, not a government unit cost.\n")
        return [
            {**base, "chunk_id": "SAMADHAN_FLOUR_MILL_PROJECT_COST_P5", "source_page": 5, "text": notice + (
                "Mini Flour Mill (Atta, Maida, Sooji, Chokar): total project cost ₹32.93 lakh (page 5).\n"
                "- Plant and machinery: ₹23.84 lakh\n- Furniture and office equipment: ₹0.70 lakh\n"
                "- Erection and consultancy: ₹0.45 lakh\n- Pre-operative expenses: ₹2.38 lakh\n"
                "- Working capital margin: ₹5.56 lakh\n"
                "Means of finance: own contribution ₹14.19 lakh, bank term loan ₹18.74 lakh.")},
            {**base, "chunk_id": "SAMADHAN_FLOUR_MILL_MANPOWER_CAPACITY_P4_P8", "source_page": 4, "text": notice + (
                "Flour mill staffing and output (pages 4, 7-8): 12 employees, annual wage bill ₹12,54,000. "
                "Installed capacity 2,400 MT a year; projections assume 60% use (1,440 MT a year).")},
        ]

    def extract_semantic_chunks(self) -> List[Dict[str, Any]]:
        """
        Builds structured semantic chunks from physical source documents.
        Preserves table layouts, line-item costs, statutory parameters, and exact page numbers.
        """
        manifest = self.load_manifest()
        sources_by_id = {s["source_id"]: s for s in manifest.get("sources", [])}
        chunks: List[Dict[str, Any]] = []

        # ============================================================
        # 1. NABARD Karnataka Unit Cost Booklet 2026-27
        #    Generated from data/processed/nabard/karnataka_benchmarks.json (every line item checked against
        #    the booklet), so the search text can never drift from the figures the engine uses.
        # ============================================================
        chunks.extend(self._nabard_chunks(sources_by_id.get("NABARD_KA_UC_BOOKLET_2026_27", {})))

        # ============================================================
        # 2. Scheme rules (NSFDC, NBCFDC, NSTFDC, PMEGP, MUDRA)
        #    Generated from the same verified rule files the finance engine reads, so what the bot
        #    retrieves and what it calculates can never disagree.
        # ============================================================
        for scheme, filename in SCHEME_RULE_FILES.items():
            chunks.extend(self._scheme_chunks(scheme, filename, sources_by_id))

        # ============================================================
        # 3. AIDIS NSS Report No. 588 (generated from data/processed/aidis/credit_statistics.json)
        # ============================================================
        chunks.extend(self._aidis_chunks(sources_by_id.get("AIDIS_NSS_77_REPORT_588", {})))

        # ============================================================
        # 4. RBI Priority Sector Lending Master Directions 2025
        #    Only wording checked against the saved PDF (printed page 6 = PDF page 9; para 10.2 on PDF page 15).
        # ============================================================
        s_rbi = sources_by_id.get("RBI_PSL_MASTER_DIRECTIONS_2025", {})
        chunks.append({
            "chunk_id": "RBI_PSL_TARGETS_AND_MICRO_ENTERPRISES_P5_P9_P15",
            "source_id": "RBI_PSL_MASTER_DIRECTIONS_2025",
            "source_title": "Master Directions - Priority Sector Lending - Targets and Classification, 2025",
            "source_organization": "Reserve Bank of India (FIDD)",
            "source_page": 9,
            "publication_year": 2025,
            "source_type": "BANKING_REGULATORY_DIRECTION",
            "verification_status": "VERIFIED_OFFICIAL",
            "document_hash": s_rbi.get("sha256", ""),
            "source_url": s_rbi.get("source_url"),
            "activity": None,
            "scheme": "RBI_PSL",
            "text": (
                "RBI Priority Sector Lending Master Directions 2025 - what banks must lend to (rules for banks, not for borrowers).\n"
                "1. Targets for domestic commercial banks (table, PDF page 9):\n"
                "   - Total priority sector: 40 per cent of Adjusted Net Bank Credit (ANBC) or CEOBSE, whichever is higher.\n"
                "   - Agriculture: 18 per cent of ANBC or CEOBSE; within this, 14 percent for Non-Corporate Farmers, "
                "out of which 10 percent for Small and Marginal Farmers.\n"
                "   - Micro Enterprises: 7.5 per cent of ANBC or CEOBSE, whichever is higher.\n"
                "   - Advances to Weaker Sections: 12 percent of ANBC or CEOBSE, whichever is higher.\n"
                "2. Allied activities (PDF page 5): activities allied to agriculture include dairy, fisheries, animal husbandry, "
                "poultry, bee-keeping, sericulture and similar activities.\n"
                "3. Khadi and Village Industries (para 10.2(i), PDF page 15): all loans to units in the KVI sector are "
                "categorised as lending to micro enterprises.\n"
                "These targets explain why banks look for such loans; they do not set any borrower's loan size or interest rate."
            )
        })

        # ============================================================
        # 5. MUDRA partner-institution criteria (refinance rules for banks, NOT borrower terms)
        # ============================================================
        s_pmmy = sources_by_id.get("PMMY_PARTNER_ELIGIBILITY", {})
        chunks.append({
            "chunk_id": "PMMY_PARTNER_REFINANCE_LIMITS_P1_P4",
            "source_id": "PMMY_PARTNER_ELIGIBILITY",
            "source_title": "Broad Eligibility Criteria for Partner Institutions",
            "source_organization": "Micro Units Development & Refinance Agency Limited (MUDRA)",
            "source_page": 1,
            "publication_year": None,
            "source_type": "INSTITUTIONAL_REFINANCE_CRITERIA",
            "verification_status": "NEEDS_SOURCE_VERIFICATION",
            "document_hash": s_pmmy.get("sha256", ""),
            "source_url": s_pmmy.get("source_url"),
            "activity": None,
            "scheme": "PMMY",
            "text": (
                "MUDRA refinance criteria for partner lending institutions (rules for banks and NBFCs, not for borrowers):\n"
                "- MUDRA refinances eligible loans up to ₹20 lakh given by partner institutions to micro units in "
                "manufacturing, trading and service sectors, rural and urban (page 1).\n"
                "- Period of refinance: not exceeding 3 years from the date of disbursement (page 4, table item E).\n"
                "Borrower loan categories (Shishu, Kishore, Tarun, Tarun Plus) are not in this document; they come from "
                "the Ministry of Finance PIB release of October 2024."
            )
        })

        # ============================================================
        # 6. Flour mill model project report (2020): NOT a government source.
        #    Kept for the record and for the DPR's clearly labelled reference figure; excluded from retrieval
        #    because retrieval only serves VERIFIED_OFFICIAL chunks.
        # ============================================================
        chunks.extend(self._samadhan_chunks(sources_by_id.get("SAMADHAN_FLOUR_MILL_PROJECT_PROFILE", {})))

        return chunks

    def build_and_index(self) -> int:
        """
        Extracts chunks, generates FastEmbed vectors, creates Qdrant collection, and upserts points.
        Returns the number of indexed chunks.
        """
        chunks = self.extract_semantic_chunks()
        os.makedirs(self.qdrant_path, exist_ok=True)

        # Save serialized chunks to JSON for audit and inspection
        catalog_path = os.path.join(self.data_root, "processed", "retrieval_chunks.json")
        with open(catalog_path, "w", encoding="utf-8") as f:
            json.dump({"total_chunks": len(chunks), "chunks": chunks}, f, indent=2)

        client = QdrantClient(url=self.qdrant_url) if self.qdrant_url else QdrantClient(path=self.qdrant_path)

        # Recreate collection
        if client.collection_exists(COLLECTION_NAME):
            client.delete_collection(COLLECTION_NAME)

        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=VECTOR_DIMENSION, distance=Distance.COSINE)
        )

        texts = [c["text"] for c in chunks]
        embeddings = list(self.embedding_model.embed(texts))

        points = []
        for idx, (chunk, vector) in enumerate(zip(chunks, embeddings)):
            points.append(PointStruct(
                id=idx + 1,
                vector=vector.tolist() if hasattr(vector, "tolist") else list(vector),
                payload=chunk
            ))

        client.upsert(collection_name=COLLECTION_NAME, points=points)
        client.close()

        logger.info(f"Successfully indexed {len(points)} authoritative chunks into Qdrant '{COLLECTION_NAME}'.")
        return len(points)

if __name__ == "__main__":
    pipeline = IngestionPipeline()
    count = pipeline.build_and_index()
    print(f"[SUCCESS] Indexed {count} authoritative chunks into Qdrant.")
