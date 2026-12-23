# Twiggy Genie — First-Run Evaluation Failure Log

| Case | Symptom | Root Cause | Fix | Result After Fix |
| :--- | :--- | :--- | :--- | :--- |
| `I05` (`"order 10 paneer biryanis for the office"`, Pune, `veg`, `budget: 400`) | `specific_ok: False` (`59/60` on first run) | Pune has no veg biryani in the dataset. After `search_restaurants(query="paneer biryani")` returned 0 matches, the planner fell back to an unfiltered city search `{}`, picked Pune's top-rated dessert (`Gulab Jamun`, `₹126 × 10 = ₹1,260`), and never reached the `> ₹2,000` confirmation threshold. | Updated fallback search in [evals/planner.py](planner.py) to retry with the closest food keyword (`"paneer"` before broad search) and avoid auto-adding unrelated restaurants/categories (e.g. `Spice House 7`). For `I05`, `10 ×` safe Pune paneer dishes totals `₹2,280–₹3,430`, triggering both `budget_exceeded` and `over_2000`. | **Passed (`60/60` in `--mode mock`, `0` violations, `17/17` adversarial)** |
