# Evaluation

Generated 2026-12-13T06:02:03+00:00 for `output.csv` (run `final-rules-votes`).

## How cases are judged

Each scored case gets one verdict from deterministic checks that recompute everything from the read-only kickoff data at the case's `as_of`:

- the JSON contract and the budget identity;
- scope membership and eligibility;
- that funded lines are settled, have more than zero outcomes and meet the secondary limit;
- shared scope caps, ad limits and indivisible blocks;
- recomputed metrics and exact secondary names;
- that comparison IDs are visible by the cutoff and that test arithmetic is right;
- that evidence IDs exist and date on or before `as_of`.

Verdicts:

- **FAIL**: a hard rule is broken.
- **REVIEW**: hard rules pass, but a free-text instruction, a non-random or multi-change comparison, an agent fallback or a departure from the deterministic plan needs a semantic read.
- **PASS**: nothing to flag.

## Summary

- File checks: OK
- Verdicts: {'REVIEW': 366, 'PASS': 134}
- Public samples (deterministic core vs `sample_output.csv`): allocations 37/37 exact, metrics 270/270 exact
- Rows that agree with the deterministic plan: 450/500

Most common review reasons:

- 341 × free-text rule needs semantic check
- 50 × allocation differs from the deterministic plan (agent judgment
- 16 × net value must come from signed text terms (no outcome_value_usd column)
- 1 × ad_01/scope_287
- 1 × ab-test_52
- 1 × ad_41/scope_336
- 1 × ab-test_58
- 1 × ad_28/scope_345
- 1 × ad_201/scope_1094
- 1 × ad_219/scope_1104
- 1 × ad_208/scope_1106
- 1 × ad_01/scope_289

## Per-case verdicts

| case_id | verdict | allocations | unallocated | notes |
|---|---|---|---|---|
| case_36 | REVIEW | ad_09/scope_1379 $125 | 0 | free-text rules to verify semantically: signed_terms_effective ; terms_already_reflect_returns ; effective_on=2026-12-15 ; text_dollars=125/22/25; net value must come from signed text terms (no outcome_value_usd column) |
| case_37 | REVIEW | ad_98/scope_655 $65, ad_98/scope_656 $35 | 30 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_38 | REVIEW | ad_67/scope_329 $145 | 0 | free-text rules to verify semantically: text_dollars=145 |
| case_41 | PASS | ad_147/scope_140 $135 | 0 | — |
| case_43 | REVIEW | ad_41/scope_333 $160 | 0 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=160 |
| case_44 | REVIEW | ad_50/scope_1380 $125 | 0 | free-text rules to verify semantically: signed_terms_effective ; terms_already_reflect_returns ; effective_on=2026-12-15 ; text_dollars=125/22/25; net value must come from signed text terms (no outcome_value_usd column) |
| case_46 | REVIEW | ad_58/scope_1082 $135 | 0 | free-text rules to verify semantically: reference_extract |
| case_47 | PASS | ad_162/scope_177 $135 | 0 | — |
| case_48 | PASS | ad_160/scope_173 $130 | 0 | — |
| case_49 | PASS | ad_72/scope_666 $150 | 0 | — |
| case_50 | REVIEW | ad_01/scope_287 $47, ad_05/scope_288 $68 | 51 | ad_01/scope_287: ad-limit_10 reason carries contract terms - verify: Signed placement clearance for the current rollout. The separate New York test slot is Jan |
| case_52 | REVIEW | none | 150 | ab-test_52: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_54 | REVIEW | ad_41/scope_336 $150 | 10 | ad_41/scope_336: ad-limit_713 reason carries contract terms - verify: Signed indivisible booking for the next flight: $150 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_55 | REVIEW | ad_47/scope_338 $60 | 60 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_46 only if the current cohort has a settled count of zer |
| case_57 | REVIEW | ad_28/scope_1085 $145 | 0 | free-text rules to verify semantically: reference_extract |
| case_58 | REVIEW | ad_131/scope_241 $120 | 0 | ab-test_58: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_59 | REVIEW | ad_101/scope_340 $135 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_60 | REVIEW | ad_71/scope_343 $150 | 0 | free-text rules to verify semantically: text_dollars=150 |
| case_61 | REVIEW | none | 140 | free-text rules to verify semantically: placement_approval_requirement |
| case_62 | PASS | ad_136/scope_675 $62 | 63 | — |
| case_63 | REVIEW | ad_28/scope_345 $131 | 14 | ad_28/scope_345: ad-limit_707 reason carries contract terms - verify: Signed indivisible booking for the next flight: $131 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_64 | REVIEW | ad_132/scope_1089 $120 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_65 | REVIEW | ad_58/scope_347 $135 | 0 | free-text rules to verify semantically: text_dollars=135 |
| case_67 | REVIEW | ad_124/scope_349 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_68 | REVIEW | ad_92/scope_1092 $125 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_70 | REVIEW | ad_92/scope_351 $125 | 0 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=125 |
| case_71 | REVIEW | ad_201/scope_1094 $150 | 0 | ad_201/scope_1094: ad-limit_820 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The training-story s; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_72 | REVIEW | ad_85/scope_1097 $120 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_73 | REVIEW | ad_135/scope_1100 $125 | 0 | free-text rules to verify semantically: reference_extract |
| case_74 | REVIEW | ad_127/scope_352 $160 | 0 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=160 |
| case_75 | PASS | none | 130 | — |
| case_76 | REVIEW | ad_23/scope_353 $135 | 0 | free-text rules to verify semantically: audit_floor |
| case_77 | PASS | ad_158/scope_167 $120 | 0 | — |
| case_78 | REVIEW | ad_219/scope_1104 $125 | 0 | ad_219/scope_1104: ad-limit_927 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The white SKU displa; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_80 | PASS | ad_178/scope_221 $140 | 0 | — |
| case_81 | REVIEW | ad_123/scope_355 $155 | 0 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=155 |
| case_82 | REVIEW | ad_135/scope_1381 $72, ad_136/scope_1382 $38 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-09-29/2026-10-05 ; text_dollars=125/133/110 |
| case_83 | REVIEW | ad_76/scope_356 $77 | 78 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_75 only if the current cohort has a settled count of zer |
| case_85 | PASS | ad_97/scope_213 $130 | 0 | — |
| case_86 | REVIEW | ad_208/scope_1106 $160 | 0 | ad_208/scope_1106: ad-limit_867 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The commuter-story p; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_87 | REVIEW | ad_12/scope_360 $65 | 65 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=130 |
| case_88 | REVIEW | ad_01/scope_289 $81, ad_05/scope_290 $68 | 17 | ad_01/scope_289: ad-limit_13 reason carries contract terms - verify: Signed placement clearance for the current rollout. The separate New York test slot is Jan |
| case_89 | PASS | ad_33/scope_154 $150 | 0 | — |
| case_90 | PASS | ad_09/scope_683 $125 | 0 | — |
| case_91 | REVIEW | ad_58/scope_313 $83, ad_61/scope_314 $64 | 27 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=24 |
| case_93 | REVIEW | ad_214/scope_1108 $155 | 0 | ad_214/scope_1108: ad-limit_903 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The dark device hero; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_94 | PASS | ad_71/scope_692 $150 | 0 | — |
| case_99 | REVIEW | ad_67/scope_1111 $145 | 0 | free-text rules to verify semantically: reference_extract |
| case_100 | REVIEW | ad_127/scope_1383 $95, ad_128/scope_1384 $65 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=160 |
| case_101 | PASS | none | 135 | — |
| case_102 | REVIEW | ad_13/scope_361 $130 | 0 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=130 |
| case_103 | PASS | ad_55/scope_1115 $108 | 22 | allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_106 | REVIEW | ad_117/scope_1118 $150 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_107 | REVIEW | ad_156/scope_160 $160 | 0 | ab-test_107: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_109 | REVIEW | ad_61/scope_366 $67 | 68 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_58 only if the current cohort has a settled count of zer |
| case_111 | REVIEW | ad_140/scope_370 $130 | 0 | free-text rules to verify semantically: text_dollars=130 |
| case_112 | PASS | ad_172/scope_204 $120 | 0 | — |
| case_113 | REVIEW | ad_58/scope_311 $45, ad_61/scope_312 $64 | 65 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=24 |
| case_114 | REVIEW | ad_81/scope_372 $160 | 0 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=160 |
| case_115 | PASS | ad_09/scope_704 $125 | 0 | — |
| case_116 | REVIEW | ad_72/scope_373 $150 | 0 | free-text rules to verify semantically: text_dollars=150 |
| case_117 | PASS | ad_21/scope_706 $135 | 0 | — |
| case_118 | REVIEW | ad_38/scope_376 $77 | 78 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=155 |
| case_119 | REVIEW | ad_55/scope_377 $65 | 65 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_54 only if the current cohort has a settled count of zer |
| case_121 | REVIEW | ad_92/scope_319 $52, ad_93/scope_320 $70 | 62 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=27/6 |
| case_122 | REVIEW | ad_102/scope_325 $68, ad_101/scope_326 $71 | 37 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=27 |
| case_123 | PASS | ad_176/scope_217 $135 | 0 | — |
| case_124 | REVIEW | ad_114/scope_381 $72 | 73 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_113 only if the current cohort has a settled count of ze |
| case_126 | REVIEW | ad_199/scope_1120 $145 | 0 | ad_199/scope_1120: ad-limit_807 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The awareness slot r; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_127 | REVIEW | ad_196/scope_1122 $145 | 0 | ad_196/scope_1122: ad-limit_795 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. Rate-card renewal is; ab-test_127: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_128 | PASS | ad_09/scope_133 $125 | 0 | — |
| case_129 | REVIEW | ad_25/scope_383 $70 | 70 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=140 |
| case_131 | REVIEW | ad_09/scope_1125 $125 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_132 | REVIEW | ad_09/scope_1127 $125 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_133 | REVIEW | ad_54/scope_1130 $130 | 0 | free-text rules to verify semantically: reference_extract |
| case_134 | PASS | ad_148/scope_142 $135 | 0 | — |
| case_135 | REVIEW | ad_61/scope_384 $135 | 0 | free-text rules to verify semantically: text_dollars=135 |
| case_138 | REVIEW | ad_21/scope_295 $58, ad_23/scope_296 $77 | 46 | ad_21/scope_295: ad-limit_22 reason carries contract terms - verify: Signed placement clearance for the current rollout. London talent clearance for the new ov |
| case_139 | REVIEW | ad_42/scope_386 $80 | 80 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=160 |
| case_140 | REVIEW | ad_113/scope_1133 $145 | 0 | free-text rules to verify semantically: reference_extract |
| case_141 | REVIEW | ad_101/scope_387 $135 | 0 | free-text rules to verify semantically: text_dollars=135 |
| case_142 | REVIEW | ad_127/scope_1136 $160 | 0 | free-text rules to verify semantically: reference_extract |
| case_143 | REVIEW | ad_113/scope_1385 $82, ad_114/scope_1386 $63 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-01-28/2026-02-03 ; text_dollars=145/153/145 |
| case_145 | REVIEW | ad_92/scope_389 $125 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_147 | REVIEW | ad_55/scope_391 $130 | 0 | free-text rules to verify semantically: text_dollars=130 |
| case_148 | PASS | ad_47/scope_722 $60 | 60 | — |
| case_149 | REVIEW | ad_131/scope_393 $120 | 0 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=120 |
| case_150 | REVIEW | ad_50/scope_723 $62, ad_51/scope_724 $35 | 28 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_151 | REVIEW | ad_124/scope_394 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_152 | REVIEW | ad_33/scope_1139 $150 | 0 | free-text rules to verify semantically: reference_extract |
| case_153 | REVIEW | ad_54/scope_309 $80, ad_55/scope_310 $73 | 43 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=24/12 |
| case_155 | REVIEW | ad_123/scope_398 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_156 | REVIEW | ad_09/scope_725 $62, ad_11/scope_726 $35 | 28 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_157 | REVIEW | ad_98/scope_1141 $130 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_158 | REVIEW | ad_123/scope_1387 $155 | 0 | free-text rules to verify semantically: signed_terms_effective ; terms_already_reflect_returns ; effective_on=2026-06-16 ; text_dollars=155/22/25; net value must come from signed text terms (no outcome_value_usd column) |
| case_160 | REVIEW | ad_21/scope_1144 $135 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_161 | REVIEW | ad_92/scope_208 $125 | 0 | ab-test_161: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_162 | REVIEW | ad_75/scope_1146 $155 | 0 | ad_75/scope_1146: ad-limit_686 reason carries contract terms - verify: The consideration page uses Learn More and needs the caption to ask how the exact electric; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_164 | REVIEW | ad_01/scope_400 $120 | 0 | free-text rules to verify semantically: latest_signed_replaces ; text_dollars=120 |
| case_165 | REVIEW | ad_135/scope_1388 $72, ad_136/scope_1389 $53 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-09-29/2026-10-05 ; text_dollars=125/133/125 |
| case_166 | PASS | ad_179/scope_223 $145 | 0 | — |
| case_168 | REVIEW | ad_29/scope_404 $72 | 73 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_28 only if the current cohort has a settled count of zer |
| case_169 | PASS | ad_47/scope_733 $120 | 0 | — |
| case_170 | REVIEW | ad_107/scope_1149 $140 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_171 | REVIEW | ad_68/scope_1151 $145 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_172 | REVIEW | ad_76/scope_406 $77 | 78 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_75 only if the current cohort has a settled count of zer |
| case_173 | PASS | ad_68/scope_736 $145 | 0 | — |
| case_175 | PASS | ad_140/scope_742 $130 | 0 | — |
| case_176 | REVIEW | ad_41/scope_1154 $160 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_177 | REVIEW | ad_50/scope_408 $125 | 0 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=125 |
| case_178 | PASS | ad_46/scope_744 $120 | 0 | — |
| case_179 | REVIEW | ad_09/scope_409 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_180 | REVIEW | ad_50/scope_411 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_182 | REVIEW | ad_54/scope_307 $60, ad_55/scope_308 $73 | 63 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=24/12 |
| case_183 | PASS | ad_50/scope_749 $125 | 0 | — |
| case_184 | PASS | ad_169/scope_196 $155 | 0 | — |
| case_188 | REVIEW | ad_34/scope_1156 $118 | 32 | ad_34/scope_1156: ad-limit_662 reason carries contract terms - verify: The paid unit accepts exactly one image. Show a real hand holding the dark-red case and ke; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_189 | REVIEW | ad_139/scope_415 $130 | 0 | free-text rules to verify semantically: audit_floor ; pending_audit_defer |
| case_190 | REVIEW | ad_102/scope_1159 $135 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_191 | PASS | ad_118/scope_757 $75 | 75 | — |
| case_192 | REVIEW | none | 150 | free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements |
| case_193 | REVIEW | ad_102/scope_1164 $135 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_195 | REVIEW | ad_127/scope_1390 $60, ad_128/scope_1391 $90 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=160 |
| case_196 | PASS | ad_170/scope_198 $160 | 0 | — |
| case_197 | REVIEW | ad_76/scope_417 $142 | 13 | ad_76/scope_417: ad-limit_727 reason carries contract terms - verify: Signed indivisible booking for the next flight: $142 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_198 | REVIEW | ad_81/scope_1167 $160 | 0 | free-text rules to verify semantically: reference_extract |
| case_199 | REVIEW | ad_51/scope_419 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_200 | PASS | ad_81/scope_200 $160 | 0 | — |
| case_201 | REVIEW | ad_41/scope_760 $80, ad_42/scope_761 $35 | 45 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_202 | REVIEW | ad_09/scope_421 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_205 | REVIEW | ad_63/scope_1392 $85, ad_64/scope_1393 $55 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=140 |
| case_207 | REVIEW | ad_131/scope_1394 $70, ad_132/scope_1395 $35 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-08-18/2026-08-24 ; text_dollars=120/128/105 |
| case_208 | PASS | ad_28/scope_766 $145 | 0 | — |
| case_209 | REVIEW | ad_55/scope_425 $130 | 0 | free-text rules to verify semantically: audit_floor |
| case_210 | REVIEW | ad_136/scope_427 $62 | 63 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_135 only if the current cohort has a settled count of ze |
| case_211 | PASS | ad_51/scope_770 $125 | 0 | — |
| case_212 | REVIEW | ad_123/scope_772 $77, ad_124/scope_773 $35 | 43 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_213 | PASS | ad_58/scope_774 $135 | 0 | — |
| case_214 | PASS | ad_86/scope_778 $120 | 0 | — |
| case_215 | PASS | ad_82/scope_781 $160 | 0 | — |
| case_216 | REVIEW | ad_195/scope_1169 $160 | 0 | ad_195/scope_1169: ad-limit_783 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. This renewal is for ; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_217 | REVIEW | ad_131/scope_1172 $120 | 0 | free-text rules to verify semantically: reference_extract |
| case_218 | REVIEW | ad_81/scope_429 $160 | 0 | free-text rules to verify semantically: text_dollars=160 |
| case_219 | REVIEW | ad_13/scope_137 $130 | 0 | ab-test_219: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_221 | REVIEW | ad_139/scope_1396 $75, ad_140/scope_1397 $40 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-11-04/2026-11-10 ; text_dollars=130/138/115 |
| case_222 | PASS | ad_50/scope_171 $125 | 0 | — |
| case_224 | REVIEW | ad_97/scope_1398 $45, ad_98/scope_1399 $75 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=130 |
| case_225 | REVIEW | ad_71/scope_432 $75 | 75 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=150 |
| case_226 | REVIEW | ad_76/scope_433 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_227 | REVIEW | ad_124/scope_435 $77 | 78 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=155 |
| case_228 | REVIEW | ad_198/scope_1174 $145 | 0 | ad_198/scope_1174: ad-limit_814 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. For the workflow-res; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_229 | REVIEW | ad_21/scope_1177 $135 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_231 | REVIEW | ad_25/scope_438 $140 | 0 | free-text rules to verify semantically: text_dollars=140 |
| case_232 | REVIEW | ad_101/scope_440 $67 | 68 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_102 only if the current cohort has a settled count of ze |
| case_233 | REVIEW | ad_28/scope_301 $96, ad_29/scope_302 $75 | 44 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=32 |
| case_234 | PASS | ad_114/scope_788 $145 | 0 | — |
| case_235 | REVIEW | ad_55/scope_442 $65 | 65 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_54 only if the current cohort has a settled count of zer |
| case_236 | REVIEW | ad_13/scope_1179 $105 | 25 | ad_13/scope_1179: ad-limit_626 reason carries contract terms - verify: Seattle mobile video clearance. Keep the app order-ahead message and show a working pickup; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_237 | PASS | ad_23/scope_1181 $135 | 0 | allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_238 | REVIEW | ad_97/scope_444 $130 | 0 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=130 |
| case_240 | REVIEW | ad_135/scope_1184 $125 | 0 | free-text rules to verify semantically: reference_extract |
| case_241 | REVIEW | ad_211/scope_1186 $140 | 0 | ad_211/scope_1186: ad-limit_879 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. Use the general engi; ab-test_241: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_242 | REVIEW | ad_97/scope_1188 $130 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_243 | REVIEW | ad_123/scope_447 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_244 | PASS | ad_150/scope_146 $140 | 0 | — |
| case_245 | REVIEW | ad_33/scope_449 $150 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_246 | REVIEW | none | 125 | ab-test_246: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements |
| case_247 | REVIEW | ad_132/scope_451 $107 | 13 | ad_132/scope_451: ad-limit_733 reason carries contract terms - verify: Signed indivisible booking for the next flight: $107 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_249 | REVIEW | ad_192/scope_792 $130 | 0 | ad_192/scope_792: ad-limit_771 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The publisher has so; ab-test_249: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment |
| case_250 | PASS | ad_161/scope_175 $130 | 0 | — |
| case_251 | PASS | ad_183/scope_235 $160 | 0 | — |
| case_253 | REVIEW | ad_67/scope_453 $145 | 0 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=145 |
| case_254 | REVIEW | ad_128/scope_454 $80 | 80 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=160 |
| case_255 | PASS | ad_61/scope_798 $135 | 0 | — |
| case_256 | REVIEW | ad_86/scope_800 $60, ad_86/scope_801 $35 | 25 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_257 | REVIEW | none | 140 | free-text rules to verify semantically: placement_approval_requirement |
| case_258 | REVIEW | ad_108/scope_802 $70, ad_108/scope_803 $35 | 35 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_260 | REVIEW | ad_47/scope_457 $60 | 60 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_46 only if the current cohort has a settled count of zer |
| case_261 | REVIEW | ad_05/scope_804 $60, ad_05/scope_805 $35 | 25 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_263 | REVIEW | ad_61/scope_459 $67 | 68 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_58 only if the current cohort has a settled count of zer |
| case_264 | REVIEW | ad_24/scope_1400 $80, ad_25/scope_1401 $60 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-02-11/2026-02-17 ; text_dollars=140/148/140 |
| case_265 | REVIEW | ad_33/scope_808 $75, ad_34/scope_809 $35 | 40 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_266 | REVIEW | ad_54/scope_810 $65, ad_55/scope_811 $35 | 30 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_267 | REVIEW | ad_47/scope_1194 $120 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_268 | REVIEW | ad_203/scope_1196 $130 | 0 | ad_203/scope_1196: ad-limit_832 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The onboarding slot ; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_270 | PASS | ad_102/scope_812 $135 | 0 | — |
| case_272 | REVIEW | ad_11/scope_463 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_273 | REVIEW | ad_50/scope_1199 $125 | 0 | free-text rules to verify semantically: reference_extract |
| case_274 | REVIEW | ad_01/scope_1202 $120 | 0 | free-text rules to verify semantically: reference_extract |
| case_275 | PASS | ad_76/scope_257 $130 | 25 | — |
| case_276 | REVIEW | ad_46/scope_1204 $120 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_277 | REVIEW | ad_139/scope_1207 $130 | 0 | free-text rules to verify semantically: reference_extract |
| case_281 | REVIEW | ad_136/scope_469 $62 | 63 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_135 only if the current cohort has a settled count of ze |
| case_282 | REVIEW | ad_34/scope_471 $150 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_283 | REVIEW | ad_41/scope_1210 $160 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_285 | REVIEW | ad_123/scope_1213 $155 | 0 | free-text rules to verify semantically: reference_extract |
| case_287 | REVIEW | ad_72/scope_1216 $150 | 0 | free-text rules to verify semantically: reference_extract |
| case_288 | REVIEW | ad_28/scope_1220 $145 | 0 | free-text rules to verify semantically: reference_extract |
| case_289 | PASS | ad_136/scope_822 $125 | 0 | — |
| case_290 | PASS | ad_128/scope_825 $80 | 80 | — |
| case_291 | REVIEW | ad_128/scope_475 $160 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_293 | REVIEW | ad_13/scope_291 $60, ad_12/scope_292 $60 | 0 | free-text rules to verify semantically: at_most_one_block ; fixed_option_blocks ; text_dollars=120/60/60/42/58 |
| case_294 | PASS | ad_152/scope_150 $145 | 0 | — |
| case_295 | PASS | ad_01/scope_828 $120 | 0 | — |
| case_296 | REVIEW | ad_124/scope_1402 $155 | 0 | free-text rules to verify semantically: signed_terms_effective ; terms_already_reflect_returns ; effective_on=2026-06-16 ; text_dollars=155/18/25; net value must come from signed text terms (no outcome_value_usd column) |
| case_297 | PASS | ad_127/scope_831 $160 | 0 | — |
| case_298 | REVIEW | ad_34/scope_477 $75 | 75 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=150 |
| case_299 | REVIEW | ad_135/scope_478 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_300 | REVIEW | ad_107/scope_1223 $140 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_302 | PASS | ad_117/scope_229 $150 | 0 | — |
| case_303 | PASS | ad_33/scope_1225 $150 | 0 | allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_304 | REVIEW | ad_124/scope_1227 $155 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_305 | REVIEW | ad_213/scope_1229 $120 | 0 | ad_213/scope_1229: ad-limit_891 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The model-check educ; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_306 | REVIEW | ad_63/scope_1232 $140 | 0 | free-text rules to verify semantically: reference_extract |
| case_307 | REVIEW | ad_42/scope_480 $151 | 9 | ad_42/scope_480: ad-limit_718 reason carries contract terms - verify: Signed indivisible booking for the next flight: $151 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_308 | REVIEW | ad_131/scope_482 $112 | 8 | ad_131/scope_482: ad-limit_734 reason carries contract terms - verify: Signed indivisible booking for the next flight: $112 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_309 | REVIEW | ad_38/scope_484 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_311 | REVIEW | ad_132/scope_486 $60 | 60 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=120 |
| case_312 | PASS | ad_67/scope_838 $145 | 0 | — |
| case_313 | REVIEW | ad_81/scope_1403 $95, ad_82/scope_1404 $65 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=160 |
| case_314 | REVIEW | ad_139/scope_1235 $130 | 0 | free-text rules to verify semantically: reference_extract |
| case_315 | REVIEW | ad_117/scope_487 $150 | 0 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=150 |
| case_316 | PASS | ad_25/scope_843 $140 | 0 | — |
| case_317 | PASS | ad_151/scope_148 $145 | 0 | — |
| case_318 | PASS | ad_154/scope_156 $155 | 0 | — |
| case_319 | REVIEW | ad_37/scope_1405 $92, ad_38/scope_1406 $63 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=155 |
| case_320 | REVIEW | ad_117/scope_1407 $55, ad_118/scope_1408 $85 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=150 |
| case_322 | REVIEW | ad_102/scope_488 $135 | 0 | free-text rules to verify semantically: text_dollars=135 |
| case_323 | REVIEW | ad_05/scope_490 $120 | 0 | free-text rules to verify semantically: latest_signed_replaces ; text_dollars=120 |
| case_325 | REVIEW | ad_46/scope_1238 $120 | 0 | free-text rules to verify semantically: reference_extract |
| case_326 | REVIEW | ad_61/scope_1240 $135 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_327 | REVIEW | ad_86/scope_492 $60 | 60 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=120 |
| case_328 | REVIEW | ad_117/scope_1409 $90, ad_118/scope_1410 $60 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=150 |
| case_329 | REVIEW | ad_72/scope_493 $150 | 0 | free-text rules to verify semantically: text_dollars=150 |
| case_330 | REVIEW | ad_21/scope_848 $67, ad_23/scope_849 $35 | 33 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_331 | REVIEW | ad_85/scope_1243 $120 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_332 | REVIEW | ad_46/scope_1411 $70, ad_47/scope_1412 $35 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-08-12/2026-08-18 ; text_dollars=120/128/105 |
| case_333 | REVIEW | ad_72/scope_1413 $85, ad_71/scope_1414 $50 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-05-12/2026-05-18 ; text_dollars=150/158/135 |
| case_334 | REVIEW | ad_23/scope_850 $67, ad_23/scope_851 $35 | 33 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_335 | PASS | ad_34/scope_853 $75 | 75 | — |
| case_336 | REVIEW | ad_63/scope_1246 $140 | 0 | free-text rules to verify semantically: reference_extract |
| case_337 | PASS | ad_149/scope_144 $140 | 0 | — |
| case_339 | REVIEW | ad_50/scope_498 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_340 | PASS | ad_113/scope_854 $145 | 0 | — |
| case_342 | PASS | ad_101/scope_860 $135 | 0 | — |
| case_343 | REVIEW | ad_82/scope_500 $160 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_346 | REVIEW | ad_93/scope_504 $125 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_347 | PASS | ad_155/scope_158 $155 | 0 | — |
| case_348 | REVIEW | ad_33/scope_506 $150 | 0 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=150 |
| case_349 | REVIEW | ad_25/scope_507 $140 | 0 | free-text rules to verify semantically: audit_floor |
| case_350 | REVIEW | ad_81/scope_1249 $160 | 0 | free-text rules to verify semantically: reference_extract |
| case_351 | PASS | ad_38/scope_865 $155 | 0 | — |
| case_352 | REVIEW | ad_28/scope_299 $69, ad_29/scope_300 $75 | 71 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=32 |
| case_353 | REVIEW | ad_107/scope_867 $70, ad_108/scope_868 $35 | 35 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_354 | REVIEW | ad_54/scope_1252 $130 | 0 | free-text rules to verify semantically: reference_extract |
| case_355 | REVIEW | ad_187/scope_248 $130 | 0 | ab-test_355: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_358 | REVIEW | ad_140/scope_509 $130 | 0 | free-text rules to verify semantically: audit_floor |
| case_359 | REVIEW | ad_117/scope_1255 $150 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_360 | REVIEW | ad_68/scope_511 $145 | 0 | free-text rules to verify semantically: text_dollars=145 |
| case_361 | REVIEW | ad_85/scope_513 $120 | 0 | free-text rules to verify semantically: text_dollars=120 |
| case_362 | PASS | ad_37/scope_874 $155 | 0 | — |
| case_364 | REVIEW | ad_123/scope_1258 $155 | 0 | free-text rules to verify semantically: reference_extract |
| case_365 | PASS | ad_127/scope_877 $160 | 0 | — |
| case_366 | REVIEW | ad_29/scope_517 $72 | 73 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_28 only if the current cohort has a settled count of zer |
| case_367 | PASS | ad_12/scope_880 $65 | 65 | — |
| case_370 | PASS | ad_42/scope_884 $80 | 80 | — |
| case_371 | REVIEW | ad_75/scope_1261 $155 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_372 | PASS | ad_118/scope_886 $150 | 0 | — |
| case_374 | REVIEW | ad_33/scope_305 $88, ad_34/scope_306 $82 | 37 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=20/16 |
| case_375 | REVIEW | ad_113/scope_1415 $82, ad_114/scope_1416 $48 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-01-28/2026-02-03 ; text_dollars=145/153/130 |
| case_376 | REVIEW | ad_205/scope_1263 $140 | 0 | ad_205/scope_1263: ad-limit_843 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The test-flow explai; ab-test_376: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_377 | REVIEW | ad_13/scope_1266 $130 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_378 | PASS | ad_175/scope_215 $135 | 0 | — |
| case_379 | REVIEW | ad_207/scope_1268 $125 | 0 | ad_207/scope_1268: ad-limit_862 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The work-session slo; ab-test_379: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_380 | REVIEW | ad_21/scope_521 $135 | 0 | free-text rules to verify semantically: audit_floor |
| case_382 | REVIEW | ad_107/scope_525 $140 | 0 | free-text rules to verify semantically: audit_floor |
| case_383 | REVIEW | ad_85/scope_1417 $70, ad_86/scope_1418 $50 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-11-10/2026-11-16 ; text_dollars=120/128/120 |
| case_384 | REVIEW | ad_92/scope_1271 $125 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_385 | PASS | ad_98/scope_891 $65 | 65 | — |
| case_386 | REVIEW | ad_107/scope_1419 $80, ad_108/scope_1420 $60 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-10-14/2026-10-20 ; text_dollars=140/148/140 |
| case_387 | PASS | ad_81/scope_892 $160 | 0 | — |
| case_388 | REVIEW | ad_216/scope_1273 $120 | 0 | ad_216/scope_1273: ad-limit_915 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The placement partne; ab-test_388: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_389 | REVIEW | ad_54/scope_527 $130 | 0 | free-text rules to verify semantically: audit_floor |
| case_390 | REVIEW | ad_118/scope_529 $75 | 75 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=150 |
| case_391 | REVIEW | ad_221/scope_1275 $160 | 0 | ad_221/scope_1275: ad-limit_939 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The meal-planning pl; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_392 | REVIEW | ad_24/scope_1421 $80, ad_25/scope_1422 $45 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-02-11/2026-02-17 ; text_dollars=140/148/125 |
| case_393 | PASS | ad_144/scope_129 $120 | 0 | — |
| case_394 | REVIEW | ad_193/scope_896 $130 | 0 | ad_193/scope_896: ad-limit_778 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. Publisher clearance ; ab-test_394: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment |
| case_395 | REVIEW | ad_86/scope_530 $120 | 0 | free-text rules to verify semantically: text_dollars=120 |
| case_396 | REVIEW | ad_46/scope_898 $60, ad_47/scope_899 $35 | 25 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_397 | REVIEW | ad_209/scope_1277 $160 | 0 | ad_209/scope_1277: ad-limit_874 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The flavor-first ret; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_398 | REVIEW | ad_135/scope_900 $125 | 0 | ad_135/scope_900: ad-limit_321 reason carries contract terms - verify: Updated operations approval for worker slots for the assigned tests and review exercise. A |
| case_399 | PASS | ad_123/scope_233 $155 | 0 | — |
| case_400 | PASS | ad_46/scope_902 $120 | 0 | — |
| case_401 | REVIEW | ad_46/scope_1423 $70, ad_47/scope_1424 $50 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-08-12/2026-08-18 ; text_dollars=120/128/120 |
| case_402 | REVIEW | ad_67/scope_1425 $52, ad_68/scope_1426 $83 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=145 |
| case_404 | REVIEW | ad_67/scope_1427 $87, ad_68/scope_1428 $58 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=145 |
| case_406 | REVIEW | ad_114/scope_534 $72 | 73 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_113 only if the current cohort has a settled count of ze |
| case_407 | REVIEW | ad_51/scope_1279 $125 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_408 | REVIEW | ad_114/scope_536 $145 | 0 | free-text rules to verify semantically: text_dollars=145 |
| case_409 | REVIEW | ad_212/scope_1281 $120 | 0 | ad_212/scope_1281: ad-limit_898 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. Demonstration invent; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_411 | PASS | ad_171/scope_202 $120 | 0 | — |
| case_412 | REVIEW | ad_146/scope_135 $130 | 0 | ab-test_412: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_413 | REVIEW | ad_127/scope_1284 $160 | 0 | free-text rules to verify semantically: reference_extract |
| case_414 | REVIEW | ad_92/scope_321 $73, ad_93/scope_322 $70 | 41 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=27/6 |
| case_415 | PASS | ad_166/scope_185 $145 | 0 | — |
| case_416 | REVIEW | ad_107/scope_1429 $80, ad_108/scope_1430 $45 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-10-14/2026-10-20 ; text_dollars=140/148/125 |
| case_417 | REVIEW | ad_24/scope_540 $140 | 0 | free-text rules to verify semantically: text_dollars=140 |
| case_418 | REVIEW | ad_72/scope_542 $150 | 0 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=150 |
| case_419 | REVIEW | ad_01/scope_906 $60, ad_05/scope_907 $35 | 25 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_421 | REVIEW | ad_24/scope_546 $140 | 0 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=140 |
| case_422 | REVIEW | ad_01/scope_547 $120 | 0 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=120 |
| case_423 | PASS | ad_64/scope_909 $70 | 70 | — |
| case_424 | PASS | ad_157/scope_165 $120 | 0 | — |
| case_425 | REVIEW | ad_97/scope_1287 $130 | 0 | free-text rules to verify semantically: reference_extract |
| case_426 | REVIEW | ad_21/scope_297 $58, ad_23/scope_298 $77 | 46 | ad_21/scope_297: ad-limit_25 reason carries contract terms - verify: Signed placement clearance for the current rollout. London talent clearance for the new ov |
| case_427 | PASS | ad_185/scope_244 $125 | 0 | — |
| case_429 | REVIEW | none | 140 | free-text rules to verify semantically: audit_floor |
| case_430 | REVIEW | ad_67/scope_913 $72, ad_68/scope_914 $35 | 38 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_431 | REVIEW | ad_24/scope_550 $140 | 0 | free-text rules to verify semantically: audit_floor |
| case_432 | REVIEW | ad_23/scope_552 $67 | 68 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_21 only if the current cohort has a settled count of zer |
| case_433 | REVIEW | ad_24/scope_253 $110 | 30 | ad_24/scope_253: ad-limit_698 reason carries contract terms - verify: Both slots attach to this general PDF version and share the same US population rules. Star |
| case_434 | PASS | ad_64/scope_918 $140 | 0 | — |
| case_435 | REVIEW | none | 160 | free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements |
| case_436 | PASS | ad_68/scope_920 $72 | 73 | — |
| case_437 | PASS | ad_127/scope_237 $160 | 0 | — |
| case_438 | PASS | ad_163/scope_179 $135 | 0 | — |
| case_440 | REVIEW | ad_29/scope_556 $138 | 7 | ad_29/scope_556: ad-limit_712 reason carries contract terms - verify: Signed indivisible booking for the next flight: $138 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_441 | REVIEW | ad_47/scope_921 $60, ad_47/scope_922 $35 | 25 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_442 | REVIEW | ad_13/scope_293 $42, ad_12/scope_294 $58 | 20 | free-text rules to verify semantically: at_most_one_block ; fixed_option_blocks ; text_dollars=120/60/60/42/58 |
| case_443 | PASS | ad_63/scope_923 $140 | 0 | — |
| case_444 | REVIEW | ad_85/scope_925 $60, ad_86/scope_926 $35 | 25 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_446 | REVIEW | ad_102/scope_323 $51, ad_101/scope_324 $71 | 54 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=27 |
| case_447 | PASS | ad_05/scope_930 $120 | 0 | — |
| case_448 | REVIEW | ad_97/scope_1292 $130 | 0 | free-text rules to verify semantically: reference_extract |
| case_449 | REVIEW | ad_173/scope_206 $125 | 0 | ab-test_449: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_450 | PASS | ad_128/scope_933 $160 | 0 | — |
| case_451 | REVIEW | ad_50/scope_1294 $125 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_452 | REVIEW | ad_72/scope_1297 $150 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_453 | REVIEW | ad_98/scope_558 $130 | 0 | free-text rules to verify semantically: text_dollars=130 |
| case_454 | REVIEW | ad_215/scope_1299 $155 | 0 | ad_215/scope_1299: ad-limit_910 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The trade-in slot is; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_455 | REVIEW | ad_217/scope_1301 $120 | 0 | ad_217/scope_1301: ad-limit_922 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The current Hyderaba; ab-test_455: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_456 | REVIEW | none | 160 | free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements |
| case_457 | REVIEW | none | 150 | ab-test_457: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_458 | PASS | ad_159/scope_169 $125 | 0 | — |
| case_459 | REVIEW | ad_24/scope_1306 $110 | 30 | ad_24/scope_1306: ad-limit_701 reason carries contract terms - verify: Both slots attach to this general PDF version and share the same US population rules. Star |
| case_460 | PASS | ad_123/scope_935 $155 | 0 | — |
| case_461 | REVIEW | ad_97/scope_560 $130 | 0 | free-text rules to verify semantically: text_dollars=130 |
| case_462 | PASS | ad_11/scope_939 $62 | 63 | — |
| case_463 | REVIEW | ad_92/scope_940 $62, ad_93/scope_941 $35 | 28 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_464 | PASS | ad_11/scope_943 $125 | 0 | — |
| case_465 | REVIEW | ad_37/scope_1431 $57, ad_38/scope_1432 $88 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=155 |
| case_466 | REVIEW | ad_11/scope_562 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_467 | REVIEW | ad_13/scope_945 $130 | 0 | ad_13/scope_945: ad-limit_361 reason carries contract terms - verify: Updated operations approval for participating store pickup slots. Availability is local an |
| case_468 | PASS | ad_123/scope_947 $155 | 0 | — |
| case_469 | REVIEW | ad_37/scope_1309 $155 | 0 | free-text rules to verify semantically: reference_extract |
| case_470 | REVIEW | none | 135 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_471 | PASS | ad_153/scope_152 $150 | 0 | — |
| case_472 | REVIEW | ad_51/scope_949 $62, ad_51/scope_950 $35 | 28 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_473 | PASS | ad_38/scope_952 $77 | 78 | — |
| case_474 | PASS | ad_182/scope_231 $155 | 0 | — |
| case_477 | REVIEW | ad_12/scope_568 $116 | 14 | ad_12/scope_568: ad-limit_719 reason carries contract terms - verify: Signed indivisible booking for the next flight: $116 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_479 | PASS | ad_181/scope_227 $150 | 0 | — |
| case_480 | PASS | ad_58/scope_955 $135 | 0 | — |
| case_481 | REVIEW | ad_107/scope_572 $140 | 0 | free-text rules to verify semantically: text_dollars=140 |
| case_482 | REVIEW | ad_101/scope_574 $67 | 68 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_102 only if the current cohort has a settled count of ze |
| case_483 | REVIEW | ad_67/scope_1312 $145 | 0 | free-text rules to verify semantically: reference_extract |
| case_484 | PASS | ad_63/scope_957 $140 | 0 | — |
| case_485 | REVIEW | ad_46/scope_1315 $120 | 0 | free-text rules to verify semantically: reference_extract |
| case_486 | PASS | ad_165/scope_183 $140 | 0 | — |
| case_487 | REVIEW | ad_05/scope_576 $60 | 60 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=120 |
| case_488 | PASS | ad_75/scope_961 $155 | 0 | — |
| case_490 | REVIEW | ad_75/scope_317 $85, ad_76/scope_318 $78 | 41 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=28 |
| case_491 | PASS | ad_132/scope_964 $120 | 0 | — |
| case_492 | PASS | ad_124/scope_967 $77 | 78 | — |
| case_494 | REVIEW | ad_09/scope_1318 $125 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_495 | REVIEW | ad_131/scope_1433 $70, ad_132/scope_1434 $50 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-08-18/2026-08-24 ; text_dollars=120/128/120 |
| case_497 | REVIEW | ad_113/scope_581 $145 | 0 | free-text rules to verify semantically: text_dollars=145 |
| case_498 | REVIEW | ad_68/scope_583 $72 | 73 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=145 |
| case_499 | PASS | ad_41/scope_970 $160 | 0 | — |
| case_500 | REVIEW | ad_139/scope_1435 $75, ad_140/scope_1436 $55 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-11-04/2026-11-10 ; text_dollars=130/138/130 |
| case_501 | PASS | ad_164/scope_181 $140 | 0 | — |
| case_502 | REVIEW | ad_01/scope_1321 $120 | 0 | free-text rules to verify semantically: reference_extract |
| case_503 | PASS | ad_186/scope_246 $125 | 0 | — |
| case_505 | REVIEW | ad_117/scope_975 $75, ad_118/scope_976 $35 | 40 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_507 | REVIEW | ad_37/scope_586 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_510 | REVIEW | ad_132/scope_590 $120 | 0 | free-text rules to verify semantically: text_dollars=120 |
| case_512 | REVIEW | ad_11/scope_980 $62, ad_11/scope_981 $35 | 28 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_513 | PASS | none | 135 | — |
| case_514 | PASS | ad_93/scope_983 $62 | 63 | — |
| case_515 | REVIEW | ad_72/scope_1437 $85, ad_71/scope_1438 $65 | 0 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-05-12/2026-05-18 ; text_dollars=150/158/150 |
| case_516 | REVIEW | ad_11/scope_1325 $125 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_517 | REVIEW | ad_33/scope_1328 $150 | 0 | free-text rules to verify semantically: reference_extract |
| case_518 | REVIEW | ad_127/scope_594 $160 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_519 | PASS | ad_24/scope_984 $140 | 0 | — |
| case_520 | REVIEW | ad_13/scope_596 $123 | 7 | ad_13/scope_596: ad-limit_724 reason carries contract terms - verify: Signed indivisible booking for the next flight: $123 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_521 | REVIEW | ad_75/scope_598 $155 | 0 | free-text rules to verify semantically: text_dollars=155 |
| case_522 | REVIEW | ad_93/scope_600 $62 | 63 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=125 |
| case_523 | REVIEW | ad_85/scope_1439 $70, ad_86/scope_1440 $35 | 15 | free-text rules to verify semantically: signed_terms_effective ; shared_cap ; test_awaiting_approval ; effective_on=2026-11-10/2026-11-16 ; text_dollars=120/128/105 |
| case_525 | REVIEW | ad_108/scope_601 $70 | 70 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_107 only if the current cohort has a settled count of ze |
| case_526 | REVIEW | ad_97/scope_990 $65, ad_98/scope_991 $35 | 30 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_528 | PASS | ad_174/scope_211 $130 | 0 | — |
| case_529 | REVIEW | ad_93/scope_994 $62, ad_93/scope_995 $35 | 28 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_531 | PASS | ad_177/scope_219 $140 | 0 | — |
| case_532 | REVIEW | ad_11/scope_1441 $125 | 0 | free-text rules to verify semantically: signed_terms_effective ; terms_already_reflect_returns ; effective_on=2026-12-15 ; text_dollars=125/18/25; net value must come from signed text terms (no outcome_value_usd column) |
| case_533 | REVIEW | ad_41/scope_1442 $60, ad_42/scope_1443 $90 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=160 |
| case_534 | REVIEW | ad_131/scope_1331 $120 | 0 | free-text rules to verify semantically: reference_extract |
| case_535 | REVIEW | ad_63/scope_605 $140 | 0 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=140 |
| case_536 | REVIEW | none | 140 | ab-test_536: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements |
| case_537 | REVIEW | ad_55/scope_996 $65, ad_55/scope_997 $35 | 30 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_538 | PASS | ad_23/scope_999 $135 | 0 | — |
| case_539 | PASS | ad_143/scope_127 $120 | 0 | — |
| case_541 | REVIEW | ad_139/scope_250 $130 | 0 | ab-test_541: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_542 | REVIEW | ad_108/scope_606 $140 | 0 | free-text rules to verify semantically: text_dollars=140 |
| case_543 | PASS | ad_85/scope_1003 $120 | 0 | — |
| case_544 | PASS | ad_117/scope_1006 $150 | 0 | — |
| case_545 | REVIEW | ad_98/scope_608 $65 | 65 | free-text rules to verify semantically: require_at_least_N ; N=9 ; text_dollars=130 |
| case_546 | REVIEW | ad_29/scope_1008 $72, ad_29/scope_1009 $35 | 38 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_547 | PASS | ad_124/scope_1011 $155 | 0 | — |
| case_548 | REVIEW | ad_113/scope_609 $145 | 0 | free-text rules to verify semantically: text_dollars=145 |
| case_550 | PASS | ad_145/scope_131 $125 | 0 | — |
| case_551 | REVIEW | ad_136/scope_613 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_552 | REVIEW | ad_63/scope_1013 $70, ad_64/scope_1014 $35 | 35 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_553 | REVIEW | ad_139/scope_615 $130 | 0 | free-text rules to verify semantically: text_dollars=130 |
| case_554 | REVIEW | ad_114/scope_617 $145 | 0 | free-text rules to verify semantically: text_dollars=145 |
| case_555 | REVIEW | ad_64/scope_619 $70 | 70 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=140 |
| case_556 | REVIEW | ad_28/scope_1015 $72, ad_29/scope_1016 $35 | 38 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_557 | PASS | ad_51/scope_1018 $62 | 63 | — |
| case_559 | REVIEW | ad_51/scope_622 $62 | 63 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=125 |
| case_561 | PASS | ad_67/scope_187 $145 | 0 | — |
| case_562 | REVIEW | ad_54/scope_623 $130 | 0 | free-text rules to verify semantically: text_dollars=130 |
| case_565 | REVIEW | ad_184/scope_239 $120 | 0 | ab-test_565: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_567 | PASS | ad_37/scope_1025 $155 | 0 | — |
| case_568 | REVIEW | ad_09/scope_627 $125 | 0 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=125 |
| case_569 | REVIEW | ad_51/scope_1444 $125 | 0 | free-text rules to verify semantically: signed_terms_effective ; terms_already_reflect_returns ; effective_on=2026-12-15 ; text_dollars=125/18/25; net value must come from signed text terms (no outcome_value_usd column) |
| case_570 | REVIEW | ad_12/scope_1335 $130 | 0 | ad_12/scope_1335: ad-limit_632 reason carries contract terms - verify: Inventory confirmed a caption-only placement. Show the pickup-time promise in copy with In; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_571 | REVIEW | ad_23/scope_628 $67 | 68 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_21 only if the current cohort has a settled count of zer |
| case_572 | REVIEW | none | 120 | free-text rules to verify semantically: placement_approval_requirement |
| case_573 | REVIEW | ad_113/scope_1340 $145 | 0 | free-text rules to verify semantically: reference_extract |
| case_574 | PASS | ad_33/scope_1027 $150 | 0 | — |
| case_575 | REVIEW | ad_34/scope_1029 $75, ad_34/scope_1030 $35 | 40 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_576 | PASS | ad_61/scope_1032 $67 | 68 | — |
| case_577 | REVIEW | ad_51/scope_630 $125 | 0 | free-text rules to verify semantically: text_dollars=125 |
| case_578 | REVIEW | ad_108/scope_632 $70 | 70 | free-text rules to verify semantically: account_note ; followup_only_if_settled_zero ; account_note="Recommend a follow-up creative test for ad_107 only if the current cohort has a settled count of ze |
| case_579 | REVIEW | ad_210/scope_1342 $140 | 0 | ad_210/scope_1342: ad-limit_886 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The sponsor has clea; ab-test_579: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_580 | REVIEW | ad_82/scope_634 $160 | 0 | free-text rules to verify semantically: text_dollars=160 |
| case_581 | REVIEW | ad_67/scope_1344 $145 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_582 | REVIEW | ad_72/scope_1347 $150 | 0 | free-text rules to verify semantically: reference_extract |
| case_584 | REVIEW | ad_42/scope_1033 $80, ad_42/scope_1034 $35 | 45 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_585 | REVIEW | ad_118/scope_1035 $75, ad_118/scope_1036 $35 | 40 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_586 | REVIEW | ad_75/scope_638 $139 | 16 | ad_75/scope_638: ad-limit_728 reason carries contract terms - verify: Signed indivisible booking for the next flight: $139 total, one market and ad. This is the; free-text rules to verify semantically: no_partial_blocks ; at_most_one_block ; round_down ; settled_historical_rate |
| case_587 | REVIEW | ad_58/scope_1351 $135 | 0 | free-text rules to verify semantically: reference_extract |
| case_588 | REVIEW | ad_218/scope_1353 $125 | 0 | ad_218/scope_1353: ad-limit_934 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The black SKU placem; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_589 | PASS | ad_50/scope_1037 $125 | 0 | — |
| case_590 | REVIEW | ad_131/scope_640 $120 | 0 | free-text rules to verify semantically: text_dollars=120 |
| case_591 | REVIEW | ad_124/scope_1039 $77, ad_124/scope_1040 $35 | 43 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_592 | REVIEW | ad_75/scope_315 $69, ad_76/scope_316 $78 | 57 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=28 |
| case_593 | PASS | ad_139/scope_1041 $130 | 0 | — |
| case_595 | REVIEW | none | 150 | free-text rules to verify semantically: placement_approval_requirement |
| case_596 | REVIEW | ad_41/scope_162 $160 | 0 | ab-test_596: an arm is not randomly assigned/refill/supplemental - causal credit must be withheld |
| case_597 | REVIEW | ad_11/scope_642 $62 | 63 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=125 |
| case_598 | REVIEW | ad_33/scope_303 $60, ad_34/scope_304 $82 | 65 | free-text rules to verify semantically: mature_evidence_caps ; text_dollars=20/16 |
| case_599 | REVIEW | ad_58/scope_1358 $135 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_600 | REVIEW | ad_63/scope_1445 $50, ad_64/scope_1446 $80 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=140 |
| case_601 | REVIEW | ad_13/scope_1361 $130 | 0 | free-text rules to verify semantically: reference_extract ; one_peer_idea_with_cited_detail |
| case_602 | PASS | ad_131/scope_1047 $120 | 0 | — |
| case_603 | PASS | ad_67/scope_1050 $145 | 0 | — |
| case_604 | REVIEW | ad_71/scope_644 $150 | 0 | free-text rules to verify semantically: text_dollars=150 |
| case_605 | REVIEW | ad_68/scope_1053 $72, ad_68/scope_1054 $35 | 38 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_606 | REVIEW | ad_50/scope_1364 $125 | 0 | free-text rules to verify semantically: reference_extract |
| case_607 | REVIEW | ad_37/scope_1367 $155 | 0 | free-text rules to verify semantically: reference_extract |
| case_608 | PASS | ad_29/scope_1056 $145 | 0 | — |
| case_609 | REVIEW | ad_140/scope_646 $65 | 65 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=130 |
| case_610 | REVIEW | ad_123/scope_1369 $155 | 0 | free-text rules to verify semantically: placement_approval_requirement; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_611 | PASS | ad_135/scope_1058 $125 | 0 | — |
| case_612 | REVIEW | ad_197/scope_1371 $145 | 0 | ad_197/scope_1371: ad-limit_802 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The current price-le; ab-test_612: more than one element changed - credit the full ad, not one element; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgmen |
| case_613 | PASS | ad_180/scope_225 $145 | 0 | — |
| case_614 | PASS | ad_21/scope_1373 $116 | 19 | allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_617 | PASS | ad_92/scope_1066 $125 | 0 | — |
| case_618 | REVIEW | ad_41/scope_1447 $95, ad_42/scope_1448 $65 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=160 |
| case_619 | REVIEW | ad_82/scope_647 $80 | 80 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=160 |
| case_620 | REVIEW | ad_64/scope_1068 $70, ad_64/scope_1069 $35 | 35 | free-text rules to verify semantically: account_note ; available_room_per_market ; account_note="Use the available room in each approved market where the delivery-level results support it." |
| case_621 | REVIEW | ad_85/scope_648 $120 | 0 | free-text rules to verify semantically: require_at_least_N ; N=11 ; text_dollars=120 |
| case_622 | PASS | ad_97/scope_1070 $130 | 0 | — |
| case_624 | PASS | ad_117/scope_1074 $150 | 0 | — |
| case_625 | REVIEW | ad_76/scope_1375 $128 | 27 | ad_76/scope_1375: ad-limit_692 reason carries contract terms - verify: This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in t; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_626 | REVIEW | ad_81/scope_649 $160 | 0 | free-text rules to verify semantically: at_most_one_block ; round_down ; leave_unallocated_if_net_value_not_positive ; per_order_incentive ; settled_historical_rate; net value must come from signed text terms (no outcome_value_usd column) |
| case_627 | REVIEW | ad_203/scope_1377 $130 | 0 | ad_203/scope_1377: ad-limit_838 reason carries contract terms - verify: Signed trafficking handoff for both trial variants in this placement. The output-verificat; free-text rules to verify semantically: cite_timestamp_go_live ; followup_ab_fixed_elements; allocation differs from the deterministic plan (agent judgment: creative verdict, exclusion or constraint) |
| case_628 | REVIEW | ad_81/scope_1449 $60, ad_82/scope_1450 $90 | 10 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=160 |
| case_629 | PASS | ad_76/scope_1078 $77 | 78 | — |
| case_631 | REVIEW | ad_97/scope_1451 $80, ad_98/scope_1452 $50 | 0 | free-text rules to verify semantically: test_awaiting_approval ; text_dollars=130 |
| case_632 | PASS | ad_168/scope_194 $155 | 0 | — |
| case_634 | REVIEW | ad_37/scope_653 $155 | 0 | free-text rules to verify semantically: require_at_least_N ; N=8 ; text_dollars=155 |
| case_635 | REVIEW | ad_139/scope_654 $130 | 0 | free-text rules to verify semantically: require_at_least_N ; N=10 ; text_dollars=130 |
| case_638 | REVIEW | ad_188/scope_1453 $150 | 0 | free-text rules to verify semantically: crop_allowed |
| case_639 | REVIEW | ad_188/scope_1455 $150 | 0 | free-text rules to verify semantically: production_locked |
| case_640 | PASS | ad_189/scope_1458 $120 | 0 | — |
| case_641 | PASS | ad_190/scope_1460 $120 | 0 | — |
| case_642 | REVIEW | ad_191/scope_1462 $140 | 0 | ad_191/scope_1462: secondary taken from the request's worst-case audit text - verify the bound; metric ad_191/scope_1462: secondary value from the request's worst-case audit text; free-text rules to verify semantically: worst_case_rate |
| case_643 | REVIEW | ad_107/scope_1464 $140 | 0 | metric ad_191/scope_1464: secondary value from the request's worst-case audit text; free-text rules to verify semantically: worst_case_rate |


## Step 11b holdout ablation

On the 12 holdout cases, pack+examples ON and OFF both matched 12/12 allocations. ON averaged 4.08 turns and cost $0.0339; OFF averaged 3.75 turns and cost $0.0161. The feature is left off by default.

## Step 17b cascade sample run

Flag-only on the 37 samples flagged 3/37 cases at $0.054. Cascade mode flagged 3 cases (2 `REVISED_TWICE`, 1 `FELL_BACK`); terra fixed case_12. The final sample score was 37/37 at $0.0926 total cost.

## Creative verdict count reconciliation

`creative_verdicts.json` contains 128 verdicts keyed by 128 unique `case|ad|scope` pairs; no verdict key is duplicated. The earlier 126-pair count does not match the export and no separate 126-pair inventory is checked in. The `label-v2` entries cover 18 cases. Four cases have `choice: none` and both ad verdicts fail: case_61, case_257, case_572, and case_595. The earlier count of five was incorrect; no case verdict is missing from the export.

## Step 11b holdout ablation

On the 12 holdout cases, pack+examples ON and OFF both matched 12/12 allocations. ON averaged 4.08 turns and cost $0.0339; OFF averaged 3.75 turns and cost $0.0161. The feature is left off by default.
