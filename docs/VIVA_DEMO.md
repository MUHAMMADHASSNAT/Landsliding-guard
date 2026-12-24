# 5-minute viva demo script

Before the viva: run `start.bat` and wait until http://localhost:3000 shows the coloured roads. Log in once in a
second browser window as a labeller (create one in Admin → Users). If the internet is slow, tick **Low data**.

| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | Home page, yellow banner | "LandslideGuard Murree is a student research tool, not an official warning. It shows relative landslide susceptibility of roads around Murree and raises it with rain." |
| 0:30–1:30 | Tap a red road segment | "Each road piece is ≤100 m. The colour comes from the regional XGBoost score plus the rain rule. Here are the reasons: slope, top model factors, rain in the last 72 h and next 24 h, data time and confidence. The red badge says it is experimental: we have no verified Murree sites yet." |
| 1:30–2:15 | **Route** page: Murree → Kohala | "The fastest route and a lower-risk route. The planner adds a time penalty on orange and red pieces. Neither route is called safe." Point at the red-km numbers. |
| 2:15–3:00 | **Labelling** page (satellite) | "Candidates from news and Sentinel-2 change detection are all Unverified. Only a human can verify, and a different person must do the second check. Export to CSV/GeoJSON." |
| 3:00–3:40 | **Report** page, then **Admin → Reports** | "Citizens report with an optional photo; the photo is re-encoded and its GPS data stripped. It stays private until an admin verifies it. Admins can close roads and approve alerts; everything is in the audit log." |
| 3:40–4:20 | Open `results/figures/susceptibility_cv_rocauc.png` and `MODEL_CARD.md` | "We compared LR, RF and XGBoost with spatial block cross-validation. Earthquake and trigger-unknown inventories are reported separately. We excluded land cover because 2005 scars still look bare in 2021 imagery, which would leak the label." |
| 4:20–5:00 | Toggle **اردو** | "Urdu with right-to-left layout, mobile and low-data mode. Next step: label 100–200 Murree sites, then validate and recalibrate the rule." |

Likely questions:
- *Why not call it a forecast?* No dated, verified Murree landslides to validate against (docs/risk_rule.md).
- *Why spatial CV?* Neighbouring pixels are similar; random CV would overestimate skill.
- *Where do negatives come from?* Inside the mapped area, at least 200 m from any known landslide.
- *U-Net result?* Give the held-out numbers from the Colab run. The CPU smoke run only proves the code works.
