# G9 requirements and verification through December 15

The IDs below refine the assessment inventory. Each row is a Must for the scoped study. G9 objectives are O1 reliable identity and evidence, O2 conservative inference and O3 fair, reproducible comparison. Evidence comes from the [development report](DECEMBER.md) and named tests. Paths refer to src/tracesight or experiments/witness_verification. Later tasks remain open.

| ID / parent / objective | Input and required observable behaviour | Dependency | Component and acceptance evidence | Status |
|---|---|---|---|---|
| DR01 R1 O1 | Require time, service, trace and span fields plus message or span name | T14 | telemetry._read, test_bad_schema rejects missing fields | Tested |
| FR06 R1 O1 | Exclude malformed or zero IDs from joins | DR01 | telemetry.identifier, test_load retains service but no key | Tested |
| FR07a R1 O1 | Collapse identical rows and retain original positions | DR01 | telemetry._read, test_load expects positions 0 and 1 | Tested |
| FR07b R1 O1 | Flag differing spans with the same key | FR06 | load_case, test_conflicting_span | Tested |
| FR08 R1 O1 | Apply explicit aliases while preserving case by default | DR01 | canonical, test_load maps Pay to payment | Tested |
| FR09 R1 O1 | Convert aware times to UTC nanoseconds | DR01 | test_load checks equivalent instants | Tested |
| FR10 R4 O1 | Bind every retained record to file hash and original row | DR01 | test_load checks digest and copies | Tested |
| FR11 R3 O3 | Generate sorted candidates from observed services and declared inventory | FR08 | test_separate_retrieval verifies both policies | Tested |
| FR12 R3 O3 | Supply identical frozen candidates to every method | FR11 | integration.with_learned_scores, test_missing_candidate_rejected. Comparator runs pending | Partial |
| FR13 R1 O1 | Join logs only to unique valid span contexts | FR06–07 | resolve, test_review_binding rejects duplicates | Tested |
| FR15 R1 O1 | Preserve the scoped operation name | FR13 | test_review_binding rejects other operations | Tested |
| FR16 R1 O1 | Require independent evidence for exact attempt association | FR15 | Review.attempt_reference and wrong-attempt test. Deployment evidence missing | Partial |
| FR18 R2 O1 | Reject equally blank IDs in the core compiler | FR16 | constraints_for, test_equal_invalid_scopes_cannot_certify | Tested |
| FR19 R2 O1 | Screen exact Payment events and count context types | DR01 | screen_frames, test_candidate_is_never_verified and 8-case rerun | Tested |
| FR21 R2 O1 | Establish deployed emission semantics before approval | FR19 | G1 matrix requires source build and independent review | Blocked |
| FR22 R2 O1 | Match approved record, span, revision, operation and scope | FR16,21 | resolve, test_review_binding | Fixture only |
| FR25 R2 O2 | Omitted completion adds no constraint | FR22 | controlled_missingness, restoration returns original history count | Fixture only |
| FR26 R2 O2 | Reject missing provenance and unverified events | FR18 | test_missing_evidence_or_invalid_verification | Tested |
| FR27 R2 O2 | Contradictions yield conflict | FR22 | inference.infer, test_conflicting_witnesses | Fixture only |
| FR29 R3 O2 | Compile a real case without hand-entered facts | FR21–22 | T20–22 require source cross-check | Open |
| FR54 R3 O2 | Certify only positive minimum margins above tolerance against all rivals | FR29 | test_joint_comparison_preserves_dependency and tie tests | Fixture only |
| FR63 R4 O2 | Explain each decision with evidence and score contributions | FR54 | T33–37 require traceable real CLI output | Open |
| RC01 R5 O3 | Keep labels outside inference | FR11 | test_separate_retrieval requires unchanged output after labels added | Preparation tested |
| RC02 R5 O3 | Keep exposed groups and variants out of final testing | T03 | ledger.register, test_exposure. Further review history pending | Provisional |
| ER01 R5 O3 | Count all groups including absent and multiple required roots | FR11 | candidate_coverage, test_coverage checks 1/3 recall | Tested |
| ER02 R5 O3 | Compare policies with matched observations and report coverage with error | FR54 | T38–53 require paired results | Open |
| NFR01 R6 O2 | Return incomplete on exhausted search without certification | FR54 | test_partial_search_never_certifies | Reference only |
| NFR02 R6 O3 | Measure wall time and peak RSS and freeze limits before evaluation | T36 | T46–47 require profiling log and frozen limits | Open |

Additional adapters and optimisation are Should, visualisation Could, and automatic remediation outside this study.
