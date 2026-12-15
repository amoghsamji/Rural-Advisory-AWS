"""
Retrieval Contract and Evidence Data Models for Authoritative Knowledge.
Preserves cryptographic provenance, document hashes, and bibliographic source citations.
"""
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

class RetrievedEvidence(BaseModel):
    """
    Standard evidence unit returned by the authoritative retrieval layer.
    """
    chunk_id: str
    text: str
    source_id: str
    source_title: str
    source_organization: str
    source_page: int
    publication_year: Optional[int] = None
    source_type: str  # "NABARD_UNIT_COST", "MODEL_PROJECT_PROFILE", "GOVERNMENT_SCHEME_RULE", "STATISTICAL_SURVEY_REPORT", "BANKING_REGULATORY_DIRECTION"
    verification_status: str  # "VERIFIED_OFFICIAL", "NEEDS_SOURCE_VERIFICATION", "DATA_NOT_AVAILABLE"
    relevance_score: float
    document_hash: str
    cost_nature: Optional[str] = None  # e.g., "HISTORICAL_BENCHMARK_2020"
    source_url: Optional[str] = None
    geographical_scope: Optional[str] = "Karnataka / India"
    applicability: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_citation_string(self) -> str:
        """
        Formats a standard citation from evidence metadata.
        Example: [NABARD Karnataka Unit Cost Booklet 2026-27, p.41]
        Web pages have no page number (source_page 0), so the citation names the page instead.
        """
        page = f", p.{self.source_page}" if self.source_page else ""
        sid = self.source_id
        if "NABARD" in self.source_organization:
            return f"[NABARD Karnataka Unit Cost Booklet 2026-27{page}]"
        if "SAMADHAN" in sid:
            return f"[Non-government 2020 flour mill project report (Udyami / Project SAMADHAN){page}]"
        if "PMEGP" in sid:
            return f"[PMEGP Revised Guidelines dated 07-12-2023{page}]"
        if sid.startswith("PIB_PMMY"):
            return f"[PIB release on MUDRA loans, 29-10-2024{page}]"
        if "AIDIS" in sid:
            return f"[AIDIS 2019, NSS Report No. 588{page}]"
        if "RBI" in sid:
            return f"[RBI PSL Master Directions 2025{page}]"
        if sid.startswith("PMMY"):
            return f"[MUDRA partner-institution criteria (not borrower terms){page}]"
        for prefix, org in (("NSFDC", "NSFDC"), ("NBCFDC", "NBCFDC"), ("NSTFDC", "NSTFDC")):
            if sid.startswith(prefix):
                return f"[{org} official page: {self.source_title}{page}]"
        return f"[{self.source_title}{page}]"
