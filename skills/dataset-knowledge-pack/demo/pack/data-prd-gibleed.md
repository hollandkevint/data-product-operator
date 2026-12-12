# Data PRD: GI bleed drug safety cohort

Drafted from the dataset knowledge pack in this folder. Each claim about how the dataset behaves cites a pack entry as `[pack:<id>]`.

### 1. Problem Statement

A pharmacovigilance analyst needs a GI bleed cohort with its drug exposures to size a drug safety study. Today the analyst rebuilds the cohort by hand for each question and relearns the same quirks each time. Evidence: three cohort rebuilds in the last quarter, each with a different patient count. Success is one cohort definition that returns 479 patients [pack:d3] on every run.

### 2. Data Sources and Lineage

Source: OHDSI Eunomia GiBleed, OMOP CDM 5.3, a synthetic Synthea extract.
- Type: CSV files loaded into DuckDB
- Refresh frequency: none, a pinned one-time extract
- Volume estimate: 2,694 patients and 67,707 drug records
- Known quality issues: every visit is coded inpatient, so care setting cannot be split [pack:q1]
- Known quality issues: 64 conditions have no visit link and drop out of a visit join [pack:q2]
- Known quality issues: lab values are empty and the death table has no rows [pack:qa1] [pack:qa2]
- Known quality issues: 8,652 conditions have no end date [pack:qa3]
- Access method: read-only DuckDB connection

Lineage: GiBleed CSV files -> DuckDB tables -> cohort view on condition concept 192671 [pack:d1] -> exposure table joined on person.

### 3. Consumer Contracts

- Consumer: pharmacovigilance analyst
- Format: one cohort table and one exposure table
- SLA: rebuilt on demand from the pinned extract
- Fields: person id, index date, drug concept, exposure start and end
- Access: pull, read-only

### 4. Quality Requirements

- Completeness: 0 cohort patients missing an index date
- Accuracy: the cohort count matches 479 on every rebuild [pack:d3]
- Timeliness: not applicable to a pinned extract
- Consistency: one GI bleed definition across every query [pack:d1]
- Validity: days_supply 0 is kept as a one-day record, never imputed [pack:q3] [pack:q4]

Circuit breaker: stop the build when the cohort count differs from 479.

### 5. Schema Design Direction

- Entities: person, GI bleed event, drug exposure
- Grain: one row per patient for the cohort, one row per exposure for exposures
- No slowly changing dimensions in a pinned extract

### 6. Success Metrics

- Business outcome: a drug safety question answered in days, not weeks
- Product outcome: one cohort reused across studies
- Feature outcome: the cohort rebuilds with the same count
- Leading indicator: rebuild count drift, target 0

### 7. Risks and Mitigations

- Value risk (Low): the analyst asked for this cohort, and it removes three manual rebuilds a quarter [pack:d3]
- Usability risk (Medium): an analyst may filter on visit type and lose every setting but inpatient. Mitigation: state the quirk in the table description [pack:q1]
- Feasibility risk (Low): every field the cohort needs is populated, except lab values, which it does not use [pack:qa1]
- Business viability risk (Low): the extract is free and pinned [pack:d1]
- Ethical data risk (Medium): race is unknown for 451 patients, so subgroup results by race are not reliable. Mitigation: report race as open until the source values are read [pack:o1]

### 8. Ethical Considerations

The data is synthetic and holds no PHI. Race coding is open for 451 patients [pack:o1], so no result is reported by race until that question closes.
