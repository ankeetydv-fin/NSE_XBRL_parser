import csv
import io
import json
import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional

from .evidence import FinancialFactEvidence
from .historical import (
    HistoricalFilingSnapshot,
    Observation,
    ObservationStatus,
    derive_identity_from_evidence,
    _ev_base_key,
)

logger = logging.getLogger(__name__)

@dataclass(frozen=True, slots=True)
class StatementLineItem:
    statement_section: Optional[str]
    label: Optional[str]
    source_concept_qname: str
    identity_id: str
    observations: dict[int, Observation]

@dataclass(frozen=True, slots=True)
class StatementPanel:
    symbol: str
    basis: str
    audit_status: str
    years: tuple[int, ...]
    sections: tuple[str, ...]
    line_items: list[StatementLineItem]

def assemble_statement_panel(snapshots: list[HistoricalFilingSnapshot]) -> StatementPanel:
    if not snapshots:
        return StatementPanel(
            symbol="", basis="", audit_status="", years=(), sections=(), line_items=[]
        )

    financial_years = tuple(sorted({s.financial_year for s in snapshots}))
    symbol = snapshots[0].symbol
    basis = snapshots[0].basis
    audit_status = snapshots[0].audit_status

    # 1. Map evidence_id to PresentationLineItem
    snapshot_pres_maps = {}
    global_key_counts: dict[str, int] = {}

    for s in snapshots:
        if s.status != "OBSERVED" or not s.presentation or not s.presentation_links:
            snapshot_pres_maps[s.financial_year] = {}
            continue

        pres_by_order = {item.order: item for item in s.presentation.items}
        pres_map = {}
        for link in s.presentation_links:
            pres_map[link.evidence_id] = pres_by_order.get(link.presentation_item_order)
        snapshot_pres_maps[s.financial_year] = pres_map

        local_counts: dict[str, int] = {}
        for ev in s.evidence:
            if ev.evidence_id not in pres_map:
                continue
            pres_item = pres_map[ev.evidence_id]
            if not pres_item:
                continue
            section = pres_item.statement_section or ""
            bk = _ev_base_key(ev) + "|" + section
            local_counts[bk] = local_counts.get(bk, 0) + 1

        for k, cnt in local_counts.items():
            global_key_counts[k] = max(global_key_counts.get(k, 1), cnt)

    global_dup_keys = frozenset(k for k, v in global_key_counts.items() if v > 1)

    # 2. Collect unique identities
    identity_map = {}
    label_map = {}
    order_map = {}

    for s in snapshots:
        if s.status != "OBSERVED":
            continue
        pres_map = snapshot_pres_maps.get(s.financial_year, {})
        for ev in s.evidence:
            if ev.evidence_id not in pres_map:
                continue
            pres_item = pres_map[ev.evidence_id]
            if not pres_item:
                continue

            section = pres_item.statement_section or ""
            bk = _ev_base_key(ev) + "|" + section
            is_dup = bk in global_dup_keys

            identity = derive_identity_from_evidence(ev, statement_section=section, include_ordinal=is_dup)
            iid = identity.identity_id

            if iid not in identity_map:
                identity_map[iid] = identity
                label_map[iid] = pres_item.label
                order_map[iid] = (section, s.financial_year, pres_item.order)
            else:
                _, max_year, _ = order_map[iid]
                if s.financial_year > max_year:
                    label_map[iid] = pres_item.label
                    order_map[iid] = (section, s.financial_year, pres_item.order)

    # 3. Build year_ev_index
    year_ev_index: dict[int, dict[str, FinancialFactEvidence]] = {}
    for s in snapshots:
        ev_by_iid = {}
        if s.status == "OBSERVED":
            pres_map = snapshot_pres_maps.get(s.financial_year, {})
            for ev in s.evidence:
                if ev.evidence_id not in pres_map:
                    continue
                pres_item = pres_map[ev.evidence_id]
                if not pres_item:
                    continue
                section = pres_item.statement_section or ""
                bk = _ev_base_key(ev) + "|" + section
                is_dup = bk in global_dup_keys

                identity = derive_identity_from_evidence(ev, statement_section=section, include_ordinal=is_dup)
                ev_by_iid[identity.identity_id] = ev
        year_ev_index[s.financial_year] = ev_by_iid

    # 4. Sort deterministically
    sorted_iids = sorted(
        identity_map.keys(),
        key=lambda iid: (
            order_map[iid][0] or "",
            -order_map[iid][1],
            order_map[iid][2],
            identity_map[iid].concept_qname,
            iid,
        )
    )

    line_items = []
    sections_list = []
    for iid in sorted_iids:
        identity = identity_map[iid]
        section = identity.statement_section
        if section and section not in sections_list:
            sections_list.append(section)

        obs_dict = {}
        for s in snapshots:
            fy = s.financial_year
            if s.status == "UNAVAILABLE" or not s.presentation:
                obs_dict[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=s.filing_id,
                    value=None,
                    raw_value=None,
                    status="UNAVAILABLE",
                    unit=None,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=s.xbrl_sha256,
                    period_class=None,
                    dimensions=None,
                )
                continue

            ev = year_ev_index[fy].get(iid)
            if ev:
                obs_dict[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=s.filing_id,
                    value=ev.interpreted_value,
                    raw_value=ev.raw_value,
                    status="OBSERVED",
                    unit=identity.unit_measure,
                    source_ordinal=ev.source_ordinal,
                    evidence_id=ev.evidence_id,
                    xbrl_sha256=s.xbrl_sha256,
                    period_class=ev.period_class,
                    dimensions=identity.dimensions,
                )
            else:
                obs_dict[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=s.filing_id,
                    value=None,
                    raw_value=None,
                    status="ABSENT",
                    unit=identity.unit_measure,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=s.xbrl_sha256,
                    period_class=None,
                    dimensions=identity.dimensions,
                )

        line_items.append(
            StatementLineItem(
                statement_section=section,
                label=label_map[iid],
                source_concept_qname=identity.concept_qname,
                identity_id=iid,
                observations=obs_dict,
            )
        )

    return StatementPanel(
        symbol=symbol,
        basis=basis,
        audit_status=audit_status,
        years=financial_years,
        sections=tuple(sections_list),
        line_items=line_items,
    )


class _DecimalEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return str(obj)
        return super().default(obj)


def panel_to_json(panel: StatementPanel) -> str:
    def _obs_to_dict(o: Observation) -> dict:
        return {
            "identity_id": o.identity_id,
            "financial_year": o.financial_year,
            "filing_id": o.filing_id,
            "value": o.value,
            "raw_value": o.raw_value,
            "status": o.status,
            "unit": o.unit,
            "source_ordinal": o.source_ordinal,
            "evidence_id": o.evidence_id,
            "xbrl_sha256": o.xbrl_sha256,
            "period_class": o.period_class,
            "dimensions": o.dimensions,
        }

    out = {
        "symbol": panel.symbol,
        "basis": panel.basis,
        "audit_status": panel.audit_status,
        "years": panel.years,
        "sections": panel.sections,
        "line_items": [
            {
                "statement_section": li.statement_section,
                "label": li.label,
                "source_concept_qname": li.source_concept_qname,
                "identity_id": li.identity_id,
                "observations": {str(y): _obs_to_dict(li.observations[y]) for y in panel.years},
            }
            for li in panel.line_items
        ],
    }
    return json.dumps(out, cls=_DecimalEncoder, indent=2, ensure_ascii=False)


def panel_to_csv(panel: StatementPanel) -> str:
    output = io.StringIO()
    writer = csv.writer(output)

    header = ["statement_section", "label", "source_concept_qname", "identity_id"]
    for y in panel.years:
        header.extend([f"FY{y}_status", f"FY{y}_value", f"FY{y}_raw_value", f"FY{y}_evidence_id"])
    writer.writerow(header)

    for li in panel.line_items:
        row = [
            li.statement_section or "",
            li.label or "",
            li.source_concept_qname,
            li.identity_id,
        ]
        for y in panel.years:
            obs = li.observations[y]
            row.append(obs.status)
            row.append(str(obs.value) if obs.value is not None else "")
            row.append(obs.raw_value or "")
            row.append(obs.evidence_id or "")
        writer.writerow(row)

    return output.getvalue()


def panel_to_report(panel: StatementPanel) -> str:
    lines = []
    lines.append(f"# Financial Statement Panel: {panel.symbol}")
    lines.append(f"**Basis:** {panel.basis} | **Audit Status:** {panel.audit_status}")
    lines.append("")

    years_header = " | ".join(f"FY{y}" for y in panel.years)
    sep_header = "|".join("---" for _ in panel.years)

    for section in panel.sections:
        lines.append(f"## {section}")
        lines.append(f"| Label | Concept | {years_header} |")
        lines.append(f"|---|---|{sep_header}|")

        section_items = [li for li in panel.line_items if li.statement_section == section]
        for li in section_items:
            row_vals = []
            for y in panel.years:
                obs = li.observations[y]
                if obs.status == "OBSERVED":
                    row_vals.append(str(obs.value))
                elif obs.status == "ABSENT":
                    row_vals.append("-")
                else:
                    row_vals.append("N/A")
            
            label_clean = (li.label or "").replace("\n", " ").replace("|", " ")
            row_str = " | ".join(row_vals)
            lines.append(f"| {label_clean} | `{li.source_concept_qname}` | {row_str} |")
        lines.append("")

    return "\n".join(lines)
