# LoRA experiment (Foundation Models & PEFT)

Small, separate experiment: fine-tune `Qwen/Qwen2.5-1.5B-Instruct` with QLoRA (4-bit + LoRA adapter) on Eko-Webs support data.
The live shop still uses Gemini; this is the PEFT evidence for the course.

| File | What |
|---|---|
| `build_dataset.py` | Builds `data/train.jsonl` (113) and `data/eval.jsonl` (57, new wording and attacks) from `site/src/app/data/faq.json`. No customer data. |
| `build_notebook.py` | Generates `EkoWebs_LoRA.ipynb` with the data embedded. |
| `EkoWebs_LoRA.ipynb` | Run on free Colab (T4 GPU). Compares base, base + FAQ in prompt, and LoRA tuned. Saves adapter + SHA-256 + `results.json`. |

Run: `python ml/lora/build_dataset.py && python ml/lora/build_notebook.py`, then upload the notebook to Colab.

Honest limits: tiny dataset, simple phrase-based scoring, one run, T4 is not edge hardware.
