# CarTruth — Hackathon Presentation Script, 3-Minute Demo & Judge Q&A

> **Problem Statement:** *"First-time used-car buyers cannot verify a car's history, condition or future maintenance costs."*  
> **Tagline:** *Know the car before you buy.*

---

## 1. Hackathon Presentation Script

**Slide / Opening Hook (0:00 – 0:30)**  
"Every year, millions of first-time buyers in India—students, young professionals, and middle-class families—buy a used car without reliable tools to verify whether the asking price is fair, whether the odometer or paperwork hides expensive risks, or what the car will actually cost to maintain over the next 3 to 5 years. Paid inspection services cost ₹5,000+ and aren't accessible everywhere. We built **CarTruth** to give every buyer an honest, explainable reality check before they spend a single rupee."

**Technical Solution & Architecture (0:30 – 1:15)**  
"Instead of wrapping a generic chatbot around hardcoded formulas, CarTruth combines four real engineering pillars:
1. **Reproducible ML Valuation:** We trained and compared multiple regression models—Ridge Linear Regression, Random Forest, Gradient Boosting, and HistGradientBoosting—with duplicate leakage removal before splitting, 5-fold cross-validation, temporal validation, and 80% quantile prediction intervals (`q10`–`q90`) plus permutation feature importance.
2. **13-Check Hybrid Red-Flag Engine & Transparent 0–100 Score:** Combines ML price anomaly detection with deterministic rules covering implausible mileage, odometer log inconsistencies, registration-vs-manufacturing date gaps, owner churn, missing service bills, expired insurance, active loans in our VAHAN sandbox, NGT 10-year diesel rules, and luxury parts traps. Missing fields are explicitly surfaced as uncertainty—never guessed as fraud or safety.
3. **1-, 3-, and 5-Year Maintenance & TCO Forecaster:** Breaks down 11 real Indian maintenance categories—separating scheduled servicing from wear-and-tear repairs like tyres, clutch, timing belt vs chain, and suspension—with an interactive annual-km slider.
4. **Grounded Buyer Defense Toolkit:** Generates a negotiation range, a copyable WhatsApp message in English or Hindi, a 15-point physical inspection checklist with official Parivahan links, and an append-only SQLite service ledger with a strict Monotonic Odometer Lock."

---

## 2. Three-Minute Live Demonstration Script

- **0:00 – 0:35 | Homepage & 1-Click Clean Baseline (`✓ Clean 2021 Swift`)**  
  Show the clean automotive homepage (`Know the car before you buy.`), toggle Dark/Light theme, and click **`✓ Clean 2021 Swift`**. Point out the 4 headline cards: ML Fair Market Value (`~₹4.67L`, 80% range), Risk Score (`94/100`), Year-1 Maintenance range, and plain-language summary.
- **0:35 – 1:15 | Catching Impossible Specs & Legal Traps (`🚫 Fake V8 Swift`, `🚨 Stolen i20`, `💸 BMW Repair Trap`)**  
  1. Click **`🚫 Fake V8 Swift`**: Agent 1 OEM Gatekeeper immediately blocks impossible V8 / panoramic sunroof claims on a Swift.
  2. Click **`🚨 Stolen i20`**: Agent 2 flags the NCRB stolen alert in our demo registry and halts the transaction.
  3. Click **`💸 BMW Repair Trap`**: Show how the car looks cheap at ₹9.5L, yet CarTruth exposes high luxury parts cost exposure, 10-year NCR diesel depreciation cliff, and 3-year maintenance costs.
- **1:15 – 2:00 | Maintenance & TCO + Negotiation + Hindi Mode**  
  Open the **`1/3/5-Yr Maintenance & TCO`** tab, drag the annual-km slider from 12,000 to 20,000 km/yr, and show scheduled vs possible repairs across all 11 components. Switch to **`Market & Negotiation`** to show the opening offer, clearly labelled historical benchmark listings, and toggle **`EN | हिं`** to show Hindi buyer guidance and seller message.
- **2:00 – 2:35 | Grounded AI Assistant, Compare & Inspection Checklist**  
  Open **AI Assistant** and ask *"Why is this price fair?"* — highlight that it cites only computed numbers and flags unknown fields honestly. Briefly show **Compare Cars** (3-car TCO comparison) and the **15-Point Inspection Checklist** with official Parivahan links.
- **2:35 – 3:00 | Monotonic Odometer Lock & Real ML Metrics**  
  Open **Explore Cars → Verified Garage**, switch to `SELLER` mode, and try appending `25,000 km` to a `35,000 km` Swift — show the SQLite Monotonic Odometer Lock rejecting the rollback (`HTTP 400`). Finish on **How AI Works** showing actual measured R², MAE, RMSE, MAPE, and permutation importance.

---

## 3. Anticipated Judges' Questions & Honest Answers

**Q1: Is your dataset live scraped from CarDekho or CARS24?**  
*A: No. Live scraping often violates platform terms and anti-bot controls. We built an offline, market-calibrated Indian benchmark dataset (23,446 raw rows → 23,100 clean rows across 16 brands and 29 models) and clearly label all sample comparisons as historical benchmarks. Our training script (`train_price_model.py --dataset ...`) directly accepts licensed Kaggle or partner CSVs.*

**Q2: How do you prevent data leakage and overclaiming accuracy?**  
*A: We deduplicate exact/near-duplicate listings before train-test splitting, fit all imputers and encoders inside `sklearn` `ColumnTransformer` pipelines strictly on training folds, evaluate on both random holdout and temporal Oct–Nov 2026 splits, and return `INSUFFICIENT_DATA` for unsupported vehicles outside catalog coverage.*

**Q3: How do you prevent the AI Assistant from hallucinating?**  
*A: Our assistant routes questions through a deterministic grounding layer that reads only the user's observed inputs and computed ML/rule outputs, sanitizes against prompt injection, and explicitly declares unknown fields instead of inventing service records or prices.*

**Q4: Why build a Monotonic Odometer Lock and VAHAN sandbox?**  
*A: Odometer tampering and undisclosed bank hypothecation are major real-world pain points in India. While production VAHAN/Parivahan access requires authorized API credentials (which we never spoof), our SQLite append-only ledger demonstrates how certified service milestones permanently block backward mileage edits.*

**Q5: What happens if `GEMINI_API_KEY` is missing or the network fails?**  
*A: The entire application—ML pricing, 13-rule red flags, 5-year maintenance/TCO, negotiation plans, and the English/Hindi assistant—runs 100% locally with zero paid API dependency.*
