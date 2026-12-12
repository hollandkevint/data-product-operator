# Data PRD: GiBleed NSAID safety cohort

Source: OHDSI Eunomia GiBleed, OMOP CDM 5.3 (synthetic). Built from `pack.json` in this folder. Access ceiling: L2 (drug_exposure rows only).

## 1. Problem Statement

A pharmacovigilance analyst needs to size a GI bleed cohort and its NSAID exposures for a drug safety study. Today the analyst would query the raw CDM tables and find the traps one by one: exposure rows that carry no duration [pack:Q5], a non-unique drug key [pack:Q7] and a visit table that drops almost every event on join [pack:Q10]. Evidence the need is real: the pack records 479 GI bleed persons out of 2694 [pack:Q2], every person exposed to exactly one of celecoxib or diclofenac [pack:Q3], and those traps, each of which changes a cohort count if missed. Success: the analyst gets a cohort table whose case count and per-drug exposure counts match the pack (479 cases; 355 celecoxib, 124 diclofenac) [pack:Q4] without touching the raw data, and every open question is answered or accepted as a stated limit.

## 2. Data Sources and Lineage

### Source: Eunomia GiBleed DuckDB file

- Type: single DuckDB file, OMOP CDM 5.3 layout, 13 tables [pack:D1].
- Refresh: static. Pinned by commit and hash in `pack.json` `data_pin`. No refresh.
- Volume: person 2694, condition_occurrence 65332, drug_exposure 67707, measurement 44053, visit_occurrence 1037, death 0 [pack:Q1].
- Access: read-only DuckDB connection. The operator granted L1 on six clinical tables and L2 on drug_exposure only.
- Known quality issues: drug_exposure_id repeats across rows [pack:Q7].
- Known quality issues: target NSAID rows have days_supply 0 and no duration [pack:Q5].
- Known quality issues: half of all drug rows have days_supply 0; some have days_supply above 365 [pack:Q6].
- Known quality issues: visit_occurrence links to under 1 percent of events [pack:Q10].
- Known quality issues: death is empty [pack:Q11].
- Known quality issues: measurement has no result values [pack:Q12].
- Known quality issues: several columns are null or constant in every row [pack:Q13].
- Known quality issues: death, measurement, observation and procedure columns use non-spec types [pack:D3].

### Lineage

```
gibleed.duckdb (static, pinned)
  condition_occurrence --(concept 192671)--> GI bleed cases (one row per person)
  drug_exposure --(concepts 1118084, 1124300)--> index exposure (one row per person)
  person --> demographics
        \__ join on person_id only (not visit_occurrence_id) __/
                          |
                 cohort table: one row per person
```

## 3. Consumer Contracts

### Pharmacovigilance analyst

- Format: one Parquet or CSV file, plus this PRD and the pack.
- SLA: static data, so freshness is not a concern. The file is rebuilt only when the data_pin changes.
- Fields: person_id, exposure drug (celecoxib or diclofenac) [pack:D2], exposure start date, GI bleed flag, GI bleed start date, gender_concept_id, year_of_birth.
- Grain: one row per person. Each person has one index exposure [pack:Q3] and at most one GI bleed row [pack:Q2].
- Access: pull from the private workspace. The operator reviews the file before it leaves the workspace.
- Contract rules: join events to person by person_id, never through visit_occurrence [pack:Q10]. Do not derive exposure end from days_supply [pack:Q5].

## 4. Quality Requirements

- Completeness: 0 percent null in person_id, exposure drug and exposure start date. The profile shows these are never null today [pack:Q1].
- Accuracy: case count equals 479 and per-drug counts equal 355 and 124 at the pinned data [pack:Q4]. Any drift stops the build.
- Timeliness: not applicable. The source is static.
- Consistency: one GI bleed definition, concept 192671, used by every consumer [pack:D2].
- Validity: 0 rows with exposure end before start [pack:Q6]; 0 duplicate person_id in the cohort table, even though drug_exposure_id repeats upstream [pack:Q7].

Circuit breakers: stop the build and alert the data owner if the case count differs from 479, if any person has two index exposures, or if the cohort table has a duplicate person_id.

## 5. Schema Design Direction

- Entities: person, index exposure, GI bleed outcome.
- Fact table: one row per person, holding exposure and outcome. Grain is person.
- Dimensions: drug (two values) and demographics from person.
- Slowly changing dimensions: none. The source is a static snapshot.
- Denormalization: put demographics on the person row. The cohort is small, and a flat table spares the analyst a join.
- Excluded: visit_occurrence [pack:Q10], death [pack:Q11], measurement values [pack:Q12].

## 6. Success Metrics

- Business outcome: a drug safety signal for GI bleed under celecoxib versus diclofenac is assessed with a defensible cohort.
- Product outcome: the analyst sizes the cohort and its exposures from the pack and table alone, with no raw-data queries.
- Feature outcome: `count_gibleed_cases` = 479 and `count_exposed_persons` by drug = 1844 and 850 [pack:Q3].
- Leading indicator: `pct_cold_questions_answered_from_pack` on the golden set, target 100 percent on answerable questions with zero answers to open questions.
- Trust metrics: data accuracy rate 100 percent against the pinned counts; zero rows shared outside the workspace without operator review.

Metric definitions:
- `count_gibleed_cases`: distinct person_id with condition_concept_id 192671. Grain: dataset. Window: all time. Owner: dataset operator.
- `rate_gibleed_by_drug`: GI bleed cases with that index drug divided by persons with that index drug. Grain: drug. Window: all time, since a risk window cannot come from days_supply [pack:Q5].

## 7. Risks and Mitigations

- Value risk (Medium): no unexposed group exists, so the study can only compare drugs [pack:Q3]. Mitigation: state the design as celecoxib versus diclofenac in the protocol.
- Usability risk (High): the obvious key and join both mislead; drug_exposure_id repeats [pack:Q7] and visit joins drop over 99 percent of events [pack:Q10]. Mitigation: ship the person-grain table so the analyst never makes those joins.
- Feasibility risk (High): exposure duration is absent for the target drugs [pack:Q5] and observation time is unknown [pack:OQ2]. Mitigation: use a fixed risk window set by protocol, and ask the operator for an L1 grant on observation_period.
- Feasibility risk (Medium): concept names come from public documentation, not this extract's concept table [pack:OQ4]. Mitigation: ask the operator for an L2 read of concept rows for the ids in the pack.
- Business viability risk (Low): the data is synthetic, so findings do not transfer to real patients [pack:Q4]. Mitigation: use the cohort to test the method, not to claim a signal.
- Ethical data risk (Low): race is unknown for 451 persons and the ethnicity source values are unexplained [pack:Q13] [pack:OQ1]. Mitigation: do not stratify by race or ethnicity until OQ1 is answered.

## 8. Ethical Considerations

- Bias: race_concept_id is 0 (unknown) for 451 of 2694 persons, so any race-stratified result is biased toward persons with recorded race [pack:Q13].
- Affected groups: ethnicity mapping is unexplained, since 24 source values collapse to 2 concepts [pack:OQ1].
- Transparency: the cohort rule is two concept ids and one join on person_id. It is fully stated in this PRD.
- Privacy: the data is synthetic. The pack still keeps row values out, and the operator reviews any file before it leaves the workspace.
- Veto authority: the dataset operator.
