Completed limited generator closure on November 30, 2026, against HEAD `31c72fee908cc21a1d01162e148d05a5651f4cc6` and the existing dirty working tree. **All 8 generator sources, 3,734 lines and 276,831 bytes, were fully read and semantically reviewed. There are no unread generator paths or ranges.** Every file's closure SHA256 matches its initial-read SHA256. The exact inclusive chunks, complete hashes, interpretations and supporting source excerpts are in `generator-read-ledger.json` beside this report.

These are static findings from actual generator source and current checked-in artifacts. No generator, training, compiler or tests were run, and this lane made no repository edits. Supporting-file hashes and extracted examples do not imply full semantic coverage of those supporting files.

1. **G01 — The currently recommended report generator describes an obsolete model as matching the codebase.** `docs/README.md:37–42` explicitly recommends `build_clean_accessible_report.py` to regenerate the most complete official report. That generator claims complete agreement with training/runtime source at line 4, but emits a five-input, 19,297-parameter residual network with 96-wide layers at lines 383–394 and approximately 18.84 KB of INT8 model storage at lines 438–440. Current `esp/include/model_data.h:2–14` instead defines an eight-input `8→32→16→1` MLP: `(8×32+32)+(32×16+16)+(16×1+1)=833` parameters and 784 INT8 weight bytes. `esp/src/tinyml_edge_engine.cpp:80–127` confirms eight inputs, Min-Max normalization, float activations/accumulation and ordinary dense layers. Regenerating the recommended report would preserve an incorrect description of the checked-in deployment. Old 19k/78k research variants are not inherently defective merely because they differ; this finding concerns their presentation through current regeneration guidance and the explicit code-agreement claim.

2. **G02 — Generated integration instructions use unavailable APIs and, for 78k examples, absent source files.** The recommended generator's embedded example calls `tinyml_19k_predict_pm25` at line 466. The same unavailable symbol appears in `build_human_scientific_report.py:401` and `generate_bulletproof_edge_ai_doc.py:415`. The practical generator's lines 449–467 require `ai/edge/export_to_c_header.py`, `model_data_78k.h`, `tinyml_edge_engine_78k.h/.cpp`, `tinyml_78k_init` and `tinyml_78k_predict`; the focused generator repeats the 78k integration at lines 391–408. The exporter path and named current firmware files do not exist. A complete symbol search of `esp/include` and `esp/src` finds none of the three old API names. Current declarations are `tinyml_predict_pm25`, `tinyml_predict_pm25_multisensor` and `tinyml_predict_pm25_advanced` in `esp/include/tinyml_edge_engine.h:49–62`. Following these generated integration steps cannot bind to the current firmware. This is established statically; no compilation was attempted.

3. **G03 — The recommended generator overstates measured-pair training provenance.** `build_clean_accessible_report.py:379–380` calls all 112,117 records synchronized physical sensor/BAM-1020 reference observations. Actual current production code includes randomized wet-weather examples (`mlops/data/data_fusion_megaset.py:102–122`), Indonesia targets calculated by a correction formula rather than independent reference readings (line 145), and synthesized Hanoi optical channels (lines 171–198 and 218–240). Its merge explicitly includes those branches at lines 255–283. The stored `unified_megaset.csv` contains their labels at lines 62,119, 72,119, 82,119 and 100,359; the exact example rows are preserved in the ledger. Thus the current corpus cannot accurately be described as entirely collocated measured BAM pairs. This finding does not claim to disprove the existence or exact count of a different historical 112,117-row dataset. Full numeric auditing belongs to main and was not repeated here.

4. **G04 — Five report generators bypass the official report location.** The docs README identifies `docs/reports/` as the official report directory, and each corresponding DOCX exists there. These save statements instead target absolute `D:\AQ\...docx` paths at the repository root:

| Generator | Save lines | Root output filename |
| --- | --- | --- |
| `build_academic_report_docx.py` | 645–646 | `Bao_Cao_Khoi_Dong_NCKH_Edge_AI_Hop_Quan_Trac.docx` |
| `build_human_scientific_report.py` | 454–455 | `Bao_Cao_Ban_Dau_NCKH_Edge_AI.docx` |
| `build_practical_edge_ai_doc.py` | 487–488 | `Tai_Lieu_Ky_Thuat_Huong_Di_Quy_Trinh_Edge_AI_Hop_Quan_Trac.docx` |
| `generate_bulletproof_edge_ai_doc.py` | 429–430 | `Bao_Cao_Huong_Di_Quy_Trinh_Edge_AI.docx` |
| `generate_focused_edge_ai_doc.py` | 422–423 | `Bao_Cao_Huong_Di_Quy_Trinh_Edge_AI.docx` |

Running one of these would leave the official report untouched, create or overwrite a separate root document, and fail to follow a checkout moved elsewhere. Bulletproof and focused generators also target the same root filename despite emitting different model generations. `build_clean_accessible_report.py:543–549` and `build_2_ai_models_doc.py:393–402` correctly resolve their official output paths and are excluded from this path finding.

Historical/proposal classification: `build_2_ai_models_doc.py` explicitly proposes two future models; its temporal TCN/GRU/attention and quantile features, and their diagram counterparts in `generate_pil_perfect_figures.py`, are not treated as evidence of current deployed behavior. The human report's acceptance metrics and fieldwork are explicitly future targets. The academic, practical and focused generators contain older 78k descriptions and hardcoded result tables; bulletproof and human describe older 19k variants. Their mere difference from the current 833-parameter model is not proof that historical results were fabricated. This closure did not independently authenticate historical measurements, field deployment, institutional approval, or external literature claims. The precise current defects above do not depend on trusting earlier audit reports.

| Fully semantically read file under `docs/generators/` | Complete lines |
| --- | ---: |
| `build_2_ai_models_doc.py` | 1–405 |
| `build_academic_report_docx.py` | 1–650 |
| `build_clean_accessible_report.py` | 1–554 |
| `build_human_scientific_report.py` | 1–459 |
| `build_practical_edge_ai_doc.py` | 1–492 |
| `generate_bulletproof_edge_ai_doc.py` | 1–434 |
| `generate_focused_edge_ai_doc.py` | 1–427 |
| `generate_pil_perfect_figures.py` | 1–313 |

Read provenance is explicit in the ledger: the first generator's full read and academic lines 1–445 were completed before conversation compaction and retained in the handoff; the remaining source ranges were fully displayed and reviewed after resumption. No search, AST pass, hashing pass or machine extraction is substituted for semantic reading. All eight source hashes are unique; no source was skipped as a duplicate.

Remaining gaps **within these eight generators: none**. Other documents and binary contents, plans, run snapshots, experiments/tests and complete numeric record analysis were reassigned to other lanes and are not claimed complete by this closure. Figures were not rendered, third-party references were not fetched, and internal `.agents` histories were not rescanned.

Evidence files:

- `C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-docs\20261130T155859Z-cb87fac0\generator-read-ledger.json`
- `C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-docs\20261130T155859Z-cb87fac0\generator-report.md`
