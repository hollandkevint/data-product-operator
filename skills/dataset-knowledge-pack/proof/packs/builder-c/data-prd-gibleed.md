# Data Product Requirements Document: OHDSI Eunomia GiBleed Cohort

## 1. Problem Statement

A pharmacovigilance analyst needs to size a GI bleed cohort and characterize its drug exposures for a drug safety study using the OHDSI Eunomia GiBleed synthetic dataset (OMOP CDM 5.3). Currently, the analyst manually writes SQL against the raw OMOP tables, which is time-consuming and error-prone due to incomplete fields (e.g., 100% NULL provider/location data, missing measurement values) and referential integrity gaps (2,649 persons in observation_period missing from person table) [pack:quality-001, pack:quality-002, pack:quality-005, pack:quality-007]. Success means a validated, documented cohort definition that produces reproducible counts (479 GI bleed cases across 479 persons) and exposure summaries, with known data limitations explicitly called out [pack:quirk-001, pack:def-004].

## 2. Data Sources and Lineage

| Source | Type | Refresh | Volume | Quality Issues | Access |
|--------|------|---------|--------|----------------|--------|
| OHDSI Eunomia GiBleed | DuckDB file | Static (synthetic) | 13 tables, ~180K rows total | Multiple fields 100% NULL; measurement values absent; death table empty; referential integrity gaps [pack:quality-001, pack:quality-002, pack:quality-003, pack:quality-004, pack:quality-005, pack:quality-006, pack:quality-007] | Read-only local file `data/gibleed.duckdb` |

**Lineage**: Synthetic OHDSI Eunomia extract → DuckDB file → Cohort extraction SQL → Analyst workspace. No transformations applied upstream.

## 3. Consumer Contracts

| Consumer | Format | SLA | Required Schema | Access |
|----------|--------|-----|-----------------|--------|
| Pharmacovigilance analyst | CSV/Parquet export + SQL views | Ad-hoc (batch) | Person_id, GI bleed index date, age at index, gender, drug exposures in ±30 day window, visit context | Pull from DuckDB via provided views |

## 4. Quality Requirements

| Dimension | Target | Current | Circuit Breaker |
|-----------|--------|---------|-----------------|
| Completeness | <1% null in required cohort fields (person_id, condition_start_date, drug_concept_id) | Person/location/provider 100% NULL; measurement values 100% NULL [pack:quality-001, pack:quality-005] | Stop if cohort-defining fields (person_id, condition_start_date) have >1% null |
| Accuracy | 99.9% match against synthetic ground truth | GI bleed count 479 verified; drug exposure counts match row counts [pack:def-004, pack:def-005] | Stop if GI bleed count ≠ 479 |
| Timeliness | N/A (static data) | N/A | N/A |
| Consistency | Single cohort definition across all consumers | Referential gap: 2,649 persons in observation_period not in person [pack:quality-007] | Warn if cohort person_ids not all in person table |
| Validity | All OMOP foreign keys resolve | Type concept IDs (32020, 5001, 38000177, 581452, 44818517) missing from concept table [pack:quirk-005] | Warn on unresolved type concept IDs |

## 5. Schema Design Direction

**Entities**: Person (demographics), ConditionOccurrence (GI bleed index event), DrugExposure (exposures), VisitOccurrence (context).

**Grain**: One row per person-GI bleed event (479 rows expected [pack:quirk-001]).

**Fact table**: `gi_bleed_cohort` with columns: person_id, index_date, age_at_index, gender_concept_id, visit_occurrence_id.

**Dimension tables**: `drug_exposure_window` (person_id, drug_concept_id, drug_name, start_date, end_date, days_supply, relative_day), `visit_context` (visit_occurrence_id, visit_concept_id, visit_start_date).

**SCD strategy**: Not applicable (static synthetic data).

**Denormalization**: Pre-join drug exposures to cohort at ±30 day window; aggregate drug classes via concept_ancestor for reporting.

## 6. Success Metrics

**Business outcome**: Reduce time-to-cohort-characterization for drug safety studies from days to hours.

**Product outcome**: Analyst generates validated GI bleed cohort with exposure summary in <30 minutes [pack:def-004, pack:def-005].

**Feature outcome**: Pre-built cohort view with drug exposure window joins and quality annotations.

**Leading indicator**: Query latency <5 seconds for cohort + exposure summary.

**Trust metrics**:
- Data accuracy rate: 99.9% (synthetic ground truth known)
- Query response time: P95 <5 seconds
- Support response time: <24 hours for cohort definition questions
- Incident count: Zero unreported data quality issues

## 7. Risks and Mitigations

| Risk | Rating | Mitigation |
|------|--------|------------|
| **Value risk**: Analyst may need mortality data (death table empty) [pack:quality-006] | Medium | Document death data absence; suggest linkage to external mortality source if needed |
| **Usability risk**: 100% NULL measurement values prevent lab-based exclusion criteria [pack:quality-005] | High | Explicitly document missing measurements; provide alternative cohort definitions using condition/drug only |
| **Feasibility risk**: Referential integrity gap (2,649 persons in observation_period not in person) [pack:quality-007] | Medium | Build cohort from person table (2,694 persons) as primary; log observation_period-only persons as separate QA metric |
| **Business viability risk**: Synthetic data limits real-world generalizability [pack:def-001] | Low | Label all outputs as "synthetic validation only"; do not use for regulatory submissions |
| **Ethical data risk**: None (synthetic data, no PHI) [pack:def-001] | Low | N/A |

## 8. Ethical Considerations

No ethical considerations identified. The dataset is fully synthetic (OHDSI Eunomia GiBleed), contains no real patient data, and carries no privacy, bias, or fairness concerns. The data pin (a11ad148a6b1b1fafb75a1e40c504c887db76fa4:081b82e84c90e2904e02c26546e46412b01cce566071c77e0c4a355c2d0612f9) confirms provenance.

---

**Known Quality Issues** (cited from pack):
- Person location/provider/care_site 100% NULL [pack:quality-001]
- Visit provider/care_site/admitting/discharge 100% NULL [pack:quality-002]
- Condition stop_reason/provider/status 100% NULL; end_date 13.2% NULL [pack:quality-003]
- Drug stop_reason/sig/route/dose 100% NULL; quantity 100% zero; days_supply 48.6% zero [pack:quality-004]
- Measurement values 100% NULL [pack:quality-005]
- Death table empty [pack:quality-006]
- 2,649 observation_period persons missing from person table [pack:quality-007]
- Type concept IDs not in vocabulary [pack:quirk-005]

**Risks** (cited from pack):
- Missing mortality data [pack:quality-006]
- Missing lab measurements [pack:quality-005]
- Referential integrity gap [pack:quality-007]
- Synthetic data generalizability [pack:def-001]