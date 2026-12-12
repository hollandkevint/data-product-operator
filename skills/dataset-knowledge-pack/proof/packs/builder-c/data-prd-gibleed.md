# Data Product Requirements Document: GiBleed Cohort for Drug Safety Study

## 1. Problem Statement

A pharmacovigilance analyst needs to size a GI bleed cohort and characterize its drug exposures for a drug safety study using the OHDSI Eunomia GiBleed synthetic dataset (OMOP CDM 5.3). Currently, the analyst must manually query across multiple OMOP tables to identify GI bleed cases, determine observation windows, and link to drug exposures—work that is error-prone and time-consuming given the data quality issues in this dataset. Success means delivering a validated, analysis-ready cohort definition with documented data limitations that the analyst can use to estimate exposure-outcome associations without re-discovering data quirks.

## 2. Data Sources and Lineage

| Source | Type | Refresh | Volume | Known Quality Issues | Access |
|--------|------|---------|--------|---------------------|--------|
| OHDSI Eunomia GiBleed | DuckDB file (read-only) | Static (synthetic) | 13 tables, ~280K rows total | See Quality Requirements | Local file: `data/gibleed.duckdb` |

**Lineage:** Source DuckDB → Cohort extraction SQL → Analysis-ready cohort table → Drug safety analysis

**Data Pin:** `a11ad148a6b1b1fafb75a1e40c504c887db76fa4:081b82e84c90e2904e02c26546e46412b01cce566071c77e0c4a355c2d0612f9`

## 3. Consumer Contracts

| Consumer | Format | SLA | Required Schema | Access |
|----------|--------|-----|-----------------|--------|
| Pharmacovigilance analyst | Parquet/CSV file + SQL definition | On-demand generation | person_id, cohort_start_date, cohort_end_date, gi_bleed_type, drug_exposure_summary | Pull via SQL/query engine |

## 4. Quality Requirements

| Dimension | Target | Current State | Circuit Breaker |
|-----------|--------|---------------|-----------------|
| Completeness | <1% nulls in required fields | **Critical gaps**: person.location_id/provider_id/care_site_id 100% null [pack:quirk-1]; condition_occurrence.provider_id/stop_reason 100% null [pack:quality-1]; drug_exposure.stop_reason 100% null [pack:quality-1]; measurement.value_as_number 100% null [pack:quality-4] | Stop if cohort-defining fields (person_id, condition_concept_id, drug_concept_id) have >5% nulls |
| Accuracy | 99.9% match against gold standard | **Critical gaps**: measurement values not in value_as_number [pack:quality-4]; drug_exposure days_supply=0 for 48.6% [pack:quirk-5]; drug_type_concept_id/route_concept_id all 0 [pack:quirk-4] | Stop if GI bleed concept IDs don't map to standard SNOMED/ICD10 |
| Timeliness | N/A (static synthetic data) | Static extract | N/A |
| Consistency | Single metric definition across consumers | **Issues**: duplicate PKs in drug_exposure (4384) and measurement (2183) [pack:quality-3]; observation_period 2 rows/person [pack:def-9] | Stop if cohort membership changes between runs |
| Validity | All business rules enforced | **Violations**: days_supply=0 invalid for exposure duration [pack:quality-2]; quantity=0, refills=0 all rows [pack:quality-2]; FK columns all null [pack:quirk-1] | Stop if GI bleed cohort has 0 persons |

## 5. Schema Design Direction

**Key Entities:**
- **Person** (dimension): 2,694 synthetic persons, demographics partially populated [pack:def-2]
- **GI Bleed Event** (fact): 479 condition_occurrence rows with concept_id 192671 (Gastrointestinal hemorrhage) + 802 with Peptic ulcer [pack:def-4]
- **Drug Exposure** (fact): 67,707 rows, 113 distinct drugs, ingredient-level eras available [pack:def-5, def-11]
- **Visit** (dimension): 1,037 inpatient visits only [pack:def-3, quirk-2]
- **Measurement** (fact): 44,053 rows but numeric values missing [pack:def-6, quirk-3]

**Grain:** Primary fact table at drug_exposure level (one row per exposure). Cohort grain: one row per person per GI bleed event.

**SCD Strategy:** Type 1 for demographics (static synthetic data). Type 2 not needed.

**Denormalization:** Pre-join drug_exposure to drug_era (ingredient level) for exposure summarization. Do not join measurement until value_as_number issue resolved [pack:quirk-3].

## 6. Success Metrics

### Outcome Metric Tree

```
Business outcome: Reduce time-to-insight for GI bleed drug safety studies by 50%
  Product outcome: Analyst generates validated cohort + exposure summary in <1 hour vs days
    Feature outcome: Pre-built cohort definition with documented data limitations
      Leading indicator: Cohort query returns consistent results with <5% nulls in key fields
```

### Trust Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| Data accuracy rate | 99.9% concept mapping validity | Spot-check concept_ids against vocabulary |
| Query response time | <30 seconds for cohort extraction | Benchmark on DuckDB |
| Support response time | <24 hours for data questions | Track analyst inquiries |
| Incident count | 0 schema drift incidents | Version pin with data_pin |

## 7. Risks and Mitigations

| Risk | Rating | Mitigation |
|------|--------|------------|
| **Value risk**: Analyst cannot trust cohort due to synthetic data quirks | High | Document every quirk in PRD and pack; provide SQL that filters/flags known issues [pack:quirk-1, pack:quirk-2, pack:quirk-3, pack:quirk-4, pack:quirk-5, pack:quirk-6, pack:quirk-7, pack:quirk-8, pack:quirk-9, pack:quirk-10] |
| **Usability risk**: Measurement values inaccessible (value_as_number all null) | High | Flag measurement table as unusable for labs/vitals until ETL fixed; use condition_occurrence for comorbidity only [pack:quirk-3, pack:quality-4] |
| **Feasibility risk**: Drug exposure duration unreliable (48.6% days_supply=0) | High | Use drug_era (ingredient level) for exposure windows; document days_supply=0 drugs [pack:quirk-5, pack:def-11] |
| **Business viability risk**: Synthetic data may not reflect real-world patterns | Medium | Clearly label all outputs as "synthetic data validation only"; do not use for regulatory submissions |
| **Ethical data risk**: Low (synthetic data, no PHI) | Low | No mitigation needed beyond standard access controls |

## 8. Ethical Considerations

No ethical considerations identified. The dataset is synthetic (OHDSI Eunomia GiBleed), contains no real patient data, and no PHI. No bias, fairness, or privacy concerns apply. The data is explicitly labeled as synthetic for methodology testing.

## Appendix: Key Pack Citations

- [pack:def-1] through [pack:def-13]: Table definitions and row counts
- [pack:quirk-1] through [pack:quirk-10]: Data quirks affecting analysis
- [pack:quality-1] through [pack:quality-4]: Quality assessment findings
- [pack:open-1] through [pack:open-9]: Open questions requiring operator input
