# GI bleed cohort and drug-exposure sizing — data PRD

Status: **private design draft, not an approved clinical study or shareable dataset.** Source: pinned OHDSI Eunomia GiBleed extract, described by the operator as synthetic OMOP CDM 5.3 [pack:def-inventory] [pack:def-purpose].

## 1. Problem statement

A pharmacovigilance analyst wants to size a GI bleed cohort and its drug exposures for a drug-safety study; that need is the operator's explicit interview answer, not a confirmed production usage pattern [pack:def-purpose]. No current workaround, usage figure or study outcome was supplied [pack:open-refresh]. The extract contains 2694 persons, 65332 condition events and 67707 drug events, but these are **not** GI bleed-specific counts [pack:def-volume]. A phenotype and observation-eligibility rule have not been established [pack:open-gibleed-codes] [pack:open-observation]. Success for the first release means an analyst-approved code set and time windows produce one reproducible eligible-person denominator and a reconciled exposure numerator, with zero silent event loss from joins; no clinical risk estimate is promised [pack:def-metrics] [pack:quirk-visit-joins].

## 2. Data sources and lineage

- **Source system and access:** One pinned local DuckDB database, `data/gibleed.duckdb`, read through Python's `duckdb.connect("data/gibleed.duckdb", read_only=True)` under operator-controlled workspace access; catalog inspection is not proof of externally approved access [pack:def-inventory]. Credentials and authorized recipients must be agreed with the operator before deployment or sharing [pack:open-refresh].
- **Refresh and size:** Refresh frequency and latency are unknown, so no automatic refresh is assumed [pack:open-refresh]. The pinned snapshot has 2694 person, 1037 visit, 65332 condition, 67707 drug, 44053 measurement and 0 death rows; daily volume and future growth are unknown [pack:def-volume].
- **Core data:** `person` is the intended person dimension; `condition_occurrence` and `drug_exposure` are intended event facts connected by `person_id`. `visit_occurrence` is an optional encounter table; `observation_period` is present in the schema but its contents were not profiled [pack:def-grain] [pack:open-observation]. `concept` and `concept_ancestor` are available as schemas, not approved terminology rows for this handoff [pack:def-inventory] [pack:open-gibleed-codes].
- **Known quality issues — event keys:** Drug and measurement event IDs collide, so raw IDs must not be assumed unique or used to deduplicate events [pack:quirk-drug-ids] [pack:quirk-measurement-ids] [pack:quirk-drug-row-review].
- **Known quality issues — joins:** Most populated event visit IDs fail to resolve to `visit_occurrence`; an inner join on visit discards most conditions, drugs and measurements [pack:quirk-visit-joins].
- **Known quality issues — drug fields:** All drug quantities are zero and 32904 drug rows have zero days supply with same-day start/end; no administered dose is inferable from these fields [pack:quirk-drug-duration].
- **Known quality issues — clinical endpoints:** All numeric measurement values are NULL, concept-valued measurements have a zero value concept, and death has no rows; do not derive numeric severity or mortality endpoints [pack:quality-measurement-values] [pack:quality-death].
- **Known quality issues — other fields:** Condition end dates can be NULL, and race and ethnicity concept IDs can be zero; neither absence nor zero should be silently assigned clinical meaning [pack:quality-condition-end] [pack:quality-demographics] [pack:open-person-source].

Proposed lineage (arrows describe a future transformation, not a completed cohort):

```text
pinned DuckDB / person + condition_occurrence [pack:def-grain]
  -> reviewed GI bleed vocabulary set [pack:open-gibleed-codes]
  -> time window + observation eligibility [pack:open-observation]
  -> eligible person-grain cohort [pack:def-metrics]
pinned DuckDB / drug_exposure [pack:def-grain]
  -> approved drug concepts and pre-index exposure window [pack:def-metrics]
  -> exposure facts with validated new row key [pack:quirk-drug-ids]
  -> private analyst-facing cohort counts/rates [pack:def-metrics]
visit_occurrence: do not inner-join without remediation [pack:quirk-visit-joins]
measurement/death: excluded from severity/mortality metrics [pack:quality-measurement-values] [pack:quality-death]
```

## 3. Consumer contracts

- **Consumer and delivery:** The named pharmacovigilance analyst receives a proposed read-only, workspace-local DuckDB view of aggregate cohort/exposure metrics, pulled under operator-approved access; do not publish a patient-level extract by default [pack:def-purpose] [pack:open-refresh]. A private SQL view or approved aggregate file is a design choice, not an existing delivery mechanism.
- **Proposed fields:** `study_version`, `phenotype_version`, `window_definition`, `eligible_person_count`, `exposed_person_count`, `exposure_rate` and `quality_gate_status`. Counts are at person grain; drug-event totals, if shown separately, are explicitly labeled as event grain [pack:def-metrics] [pack:def-grain] [pack:quirk-drug-ids]. No GI bleed-specific result is currently available [pack:open-gibleed-codes].
- **Proposed service contract:** After an approved refresh exists, target delivery within 24 hours of that refresh, p95 aggregate-query latency under 5 seconds, and 99.5% availability during agreed analyst hours. These are targets requiring owner sign-off and measurement, not observed performance or a known refresh schedule [pack:open-refresh]. Authorization, audit logging and permitted recipients remain operator decisions [pack:open-refresh].

## 4. Quality requirements and release circuit breakers

All thresholds below are **proposed release criteria**, not claims that the current source passes. Data stewardship owns source checks; the study analyst owns the phenotype and eligibility specification [pack:def-metrics].

| Dimension | Numeric target / test | Stop-and-alert rule |
|---|---|---|
| Completeness | 100% of included facts have a non-null person key and required index/start date; 100% of included persons have defined observation eligibility [pack:quality-person-keys] [pack:open-observation]. | Block cohort publication for any included row with missing required key/date or any unassessable observation eligibility [pack:open-observation]. |
| Accuracy | 100% of included phenotype/drug concepts are reviewed against an explicitly approved vocabulary version; validate clinical outcome classification against an analyst-reviewed reference before safety inference [pack:open-gibleed-codes]. | No approved code set or clinical reference => block claims of GI bleed cohort accuracy or safety effects [pack:open-gibleed-codes]. |
| Timeliness | 100% of releases labeled with source pin and refresh time; deliver within 24 hours of an agreed refresh once scheduled [pack:open-refresh]. | Unknown or missed refresh => hold the release and alert the source owner [pack:open-refresh]. |
| Consistency | 100% of released metrics use the same phenotype, window and denominator version, at the declared person or event grain [pack:def-metrics]. | Disagreeing versions or grain => block promotion; reconcile to the specification [pack:def-metrics]. |
| Validity | 100% of included events have a validated unique row key and person link; 0 silent drops in any required visit join; 0 negative supply or reversed intervals in included drug records [pack:quirk-drug-ids] [pack:quality-person-keys] [pack:quirk-visit-joins] [pack:quirk-drug-duration]. | Raw duplicate IDs as keys, unapproved visit-based inclusion, or any invalid interval => hold affected output [pack:quirk-drug-ids] [pack:quirk-visit-joins] [pack:quirk-drug-duration]. |

Baseline: person joins resolved in the approved aggregate checks, but event-to-visit links often do not, and the source drug event IDs are not unique [pack:quality-person-keys] [pack:quirk-visit-joins] [pack:quirk-drug-ids]. Monitor source-schema drift, missingness, identifier collision counts and pre/post-join person totals for each future pin [pack:def-types] [pack:quirk-visit-joins]. A synthetically consistent record is not a clinically validated record [pack:def-purpose] [pack:open-gibleed-codes].

## 5. Schema design direction

Preserve the pinned CDM source unchanged; create a derived person dimension and separate condition/drug facts linked by person key, then generate a **new validated unique exposure-row key** rather than using `drug_exposure_id` as a primary key [pack:def-grain] [pack:quirk-drug-ids] [pack:quality-person-keys]. The primary published metric grain is one eligible person per study/phenotype/window version; retain drug fact grain for auditing and aggregate drug facts to person before joining cohort counts [pack:def-metrics] [pack:quirk-drug-ids]. Keep `visit_occurrence` optional until a join policy is validated; never require the current visit inner join for cohort inclusion [pack:quirk-visit-joins]. No slowly changing dimension history is evidenced by this pinned extract: version the phenotype, source pin and output instead of inventing person-history semantics [pack:open-refresh] [pack:def-metrics]. Do not denormalize measurement severity or mortality into the cohort with these fields [pack:quality-measurement-values] [pack:quality-death].

## 6. Success metrics

**Outcome tree (proposed):** business outcome = a study analyst can evaluate a clearly bounded drug-safety question; product outcome = an approved GI bleed cohort and reproducible person/exposure denominators; feature outcome = versioned code sets, windows and zero-loss reconciliation; leading indicator = all defined quality gates pass on each approved extract [pack:def-purpose] [pack:def-metrics] [pack:open-gibleed-codes] [pack:open-observation].

| Metric | Exact intended computation, grain and window | Owner, update, edge case |
|---|---|---|
| `count_gi_bleed_patients` | `COUNT(DISTINCT c.person_id)` from condition rows `c` whose `condition_concept_id` is in the approved phenotype, whose index date falls in the approved study interval, and whose person satisfies approved observation eligibility; person grain. Not yet computed [pack:def-metrics] [pack:open-gibleed-codes] [pack:open-observation]. | Study analyst owns code set and interval; recompute per approved extract; multiple condition rows per person count once, unknown follow-up blocks release [pack:def-metrics] [pack:open-observation]. |
| `count_exposed_gi_bleed_patients` | `COUNT(DISTINCT d.person_id)` among eligible cohort people with a qualifying `drug_exposure` row `d` in the analyst-approved pre-index window and approved drug set; person grain, same extract/interval [pack:def-metrics]. | Study analyst owns exposure rules, steward owns row lineage; recompute per extract; zero days supply is not automatic exclusion and duplicate raw IDs are not deduplication evidence [pack:quirk-drug-duration] [pack:quirk-drug-ids]. |
| `rate_exposed_gi_bleed_patients` | Numerator above divided by `count_gi_bleed_patients`, only when denominator is nonzero; ratio of people, not drug rows, for the identical eligibility window [pack:def-metrics]. | Study analyst owns definition; recompute per approved extract; NULL when denominator zero or eligibility unresolved [pack:open-observation]. |
| `rate_join_preservation` | Count of included person-grain cohort members after any required join divided by count before it, per run/window; proposed target 100% [pack:quirk-visit-joins] [pack:quality-person-keys]. | Data steward checks every refresh; block silent visit-join attrition [pack:quirk-visit-joins]. |

Trust metrics (targets, not baselines): 100% release-gate pass rate on the approved code set, p95 query latency below 5 seconds, and response to analyst data-quality questions within 1 business day; steward tracks each per refresh/ticket [pack:open-gibleed-codes] [pack:open-refresh]. Because the source is synthetic and clinical verification is unresolved, no real-world drug-harm reduction target is asserted [pack:def-purpose] [pack:open-gibleed-codes].

## 7. Risks and mitigations

- **Value risk — High:** A GI bleed definition and qualifying drug list have not been clinically approved; all-condition counts could be misrepresented as the target cohort. Mitigation: obtain an analyst-signed phenotype and target drugs before publishing counts [pack:open-gibleed-codes] [pack:def-volume].
- **Usability risk — High:** Nonunique event IDs and broken visit joins invite incorrect deduplication and silent denominator loss. Mitigation: ship grain/key documentation, a validated surrogate and pre/post-join reconciliation checks alongside every metric [pack:quirk-drug-ids] [pack:quirk-measurement-ids] [pack:quirk-visit-joins].
- **Feasibility risk — High:** Observation coverage was not opened for profiling, and visit-based eligibility is currently unreliable. Mitigation: ask for separately authorized coverage evidence, choose a person-based design when clinically valid, and block washout/follow-up claims until verified [pack:open-observation] [pack:quirk-visit-joins].
- **Business viability risk — Medium:** Refresh cadence, operational owner and service cost are unknown, so a staffed recurring product may not be justified. Mitigation: pilot one private approved extract, estimate effort and obtain sign-off before scheduling a service [pack:open-refresh] [pack:def-purpose].
- **Ethical data risk — High:** A synthetic extract cannot establish real-world drug safety or fairness; zero race/ethnicity concepts and denied person-row review leave subgroup interpretation unresolved. Mitigation: label all results synthetic, avoid patient-facing/clinical use, require privacy and clinical review before any external release or real-world application [pack:def-purpose] [pack:quality-demographics] [pack:open-person-source] [pack:open-gibleed-codes].

## 8. Ethical considerations

Do not equate synthetic event patterns with an actual patient's exposure, outcome or medication quantity [pack:def-purpose] [pack:quirk-drug-duration]. Demographic mapping gaps may affect subgroup counts; no fairness or representation claim is supportable until source-value meaning is reviewed through an authorized path [pack:quality-demographics] [pack:open-person-source]. Numeric severity and mortality are not supported here [pack:quality-measurement-values] [pack:quality-death]. Document code-set version, eligibility and limitations for every analyst result [pack:def-metrics] [pack:open-gibleed-codes]. The operator/data steward controls access and can veto release; clinical and privacy reviewers must approve any extension beyond private synthetic analysis [pack:open-refresh]. Passing a structural pack checker does not prove operator consent, clinical validity or permission to share; retain the pack and PRD privately pending operator review [pack:open-refresh].
