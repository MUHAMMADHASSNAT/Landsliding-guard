# FYP report outline: LandslideGuard Murree

Fill in every number from `results/` (do not retype from memory). Figures are in `results/figures/`,
screenshots come from `scripts/screenshot.py`.

1. **Introduction:** landslides on Murree roads (news reports N01–N09, DATA.md); problem statement;
   objectives; scope (study bbox); what the tool is **not** (not an official warning, no "safe" routes).
2. **Literature review:** susceptibility mapping (LR/RF/XGBoost); earthquake vs rainfall triggers;
   deep-learning detection (Landslide4Sense); rainfall thresholds; spatial cross-validation and why random
   CV overestimates skill. Cite only papers you have read; keep the citation list in DATA.md style.
3. **Study area and data:** map figure (bbox, roads, inventories); the DATA.md summary table; what is missing
   and why (no Murree inventory, COOLR failure, no rainfall-triggered regional inventory).
4. **Methods**
   4.1 Feature engineering (GLO-30 derivatives, DEM streams, faults, SoilGrids; why WorldCover and
       dist-to-road were excluded: leakage and app use).
   4.2 Sampling (positives per polygon, negatives in the mapped area ≥200 m from slides, 1:3).
   4.3 Models and spatial block CV (5 km and 15 km), metrics (ROC-AUC, PR-AUC, F1, Brier), calibration, TreeSHAP.
   4.4 Trigger-separated experiments and transfer (Kashmir 2005 ↔ Kaghan).
   4.5 U-Net: bands (B10 dropped), chunked split, loss (weighted BCE + Dice), threshold from validation.
   4.6 Road segments (≤100 m, corridor p90) and the dynamic risk rule (docs/risk_rule.md).
   4.7 Labelling workflow: Unverified → Verified/Rejected → second check by a different person.
5. **System design:** architecture and ER diagrams (docs/ARCHITECTURE.md); security; i18n/RTL; low-data mode.
6. **Results**
   6.1 Susceptibility CV table (`results/susceptibility_cv.csv`), transfer table, calibration plot, SHAP plot.
   6.2 U-Net held-out metrics (`results/unet_metrics.json` from the Colab run; smoke metrics are NOT results).
   6.3 CHIRPS sanity check of the rain rule (n = 5, not validation).
   6.4 App: screenshots, route comparison example, API performance (cache sizes and timings).
7. **Discussion:** why the model is not validated for Murree; inventory bias (2005 earthquake slides
   dominate); domain shift; resolution (30 m DEM, 250 m soil); news-date uncertainty; what verified Murree sites would allow.
8. **Ethics and safety:** disclaimers, no official logos, human verification, privacy (EXIF stripped, no public photos before review).
9. **Conclusion and future work:** labelling 100–200 Murree sites, COOLR/HMA data, an antecedent-rain term, recalibration, SMS.
10. **Appendices:** DATA.md, MODEL_CARD.md, risk_rule.json, test report, user guide.
