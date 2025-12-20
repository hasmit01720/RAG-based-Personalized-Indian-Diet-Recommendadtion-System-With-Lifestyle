"""
Fixed evaluation script for RAG + Gemini + HuggingFace comparison.

Usage: python -m src.evaluate_rag_compare
"""
import os
import math
import time
import warnings
import pprint
from typing import List, Dict, Any, Optional

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions
from huggingface_hub import InferenceClient

from datasets import Dataset
from ragas import evaluate
from ragas.metrics import context_precision, context_recall  # use only non-LLM metrics

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from rouge_score import rouge_scorer as _rouge_module

# Suppress noisy warnings
warnings.filterwarnings("ignore", message=".*numpy.*1.x.*2.x.*")
warnings.filterwarnings("ignore", message=".*RAGAS.*generate_prompt.*")

# ------------------------
# Configuration
# ------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise EnvironmentError("GEMINI_API_KEY not set. Export GEMINI_API_KEY in your environment.")
genai.configure(api_key=GEMINI_API_KEY)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# Fixed HF Model (fallback simple generator)
HF_MODEL = os.getenv("HF_MODEL", "gpt2")
HF_API_KEY = os.getenv("HF_API_KEY")  # optional

# init HF client
hf_client = None
try:
    hf_client = InferenceClient(model=HF_MODEL, token=HF_API_KEY)
    print(f"[HF] Using model: {HF_MODEL}")
except Exception as e:
    print("[HF] InferenceClient init failed:", e)
    hf_client = None

# Models for fallbacks
sbert = SentenceTransformer("all-MiniLM-L6-v2")
rouge = _rouge_module.RougeScorer(['rougeL'], use_stemmer=True)

# ------------------------
# Test dataset
# ------------------------
TEST_DATA = [
    {
        "query": "Create a 2000-calorie Indian veg diet plan for a 30-year-old male with low folate.",
        "contexts": [
            "Folate sources include lentils, spinach, and figs. These are key for red blood cell production.",
            "Recommended daily folate intake is 400 mcg."
        ],
        "ground_truth": "Breakfast: Lentil poha (high folate). Lunch: Spinach dal with brown rice. Dinner: Fig smoothie with tofu stir fry."
    },
    {
        "query": "Suggest a diet for hypertension in non-veg, high-activity female aged 40.",
        "contexts": [
            "Garlic and potassium-rich foods help control blood pressure.",
            "Limit sodium intake below 1500mg daily."
        ],
        "ground_truth": "Breakfast: Egg whites and oatmeal. Lunch: Grilled fish with greens. Dinner: Brown rice and garlic soup."
    }
]

# ------------------------
# Helpers: parse model responses
# ------------------------
def extract_gemini_text(response) -> str:
    try:
        if getattr(response, "text", None):
            return response.text.strip()
        if getattr(response, "candidates", None):
            for cand in response.candidates:
                if getattr(cand, "text", None):
                    return cand.text.strip()
                content = getattr(cand, "content", None)
                if content:
                    parts = getattr(content, "parts", None)
                    if parts:
                        for p in parts:
                            if getattr(p, "text", None):
                                return p.text.strip()
    except Exception:
        pass
    return ""

def query_with_gemini(prompt: str, max_tokens: int = 512, temperature: float = 0.7, retries: int = 2) -> str:
    full_prompt = f"<|im_start|>system\nYou are a helpful assistant. Respond concisely but completely.<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
    for attempt in range(retries + 1):
        try:
            gm = genai.GenerativeModel(GEMINI_MODEL)
            response = gm.generate_content(
                full_prompt,
                generation_config={"max_output_tokens": int(max_tokens), "temperature": float(temperature)}
            )
            txt = extract_gemini_text(response)
            if txt and len(txt.strip()) > 50:
                return txt
            print(f"[Gemini] attempt {attempt+1}: short/empty ({len(txt)} chars)")
        except google_exceptions.ResourceExhausted as e:
            print("[Gemini] ResourceExhausted:", e)
            time.sleep(2 ** attempt)
        except Exception as e:
            print("[Gemini] error:", e)
            time.sleep(1)
    print("[Gemini] all retries failed")
    return ""

def parse_hf_response(resp) -> str:
    try:
        if resp is None:
            return ""
        if isinstance(resp, dict):
            for k in ("generated_text", "text", "generated_texts"):
                if k in resp and resp[k]:
                    val = resp[k]
                    if isinstance(val, list):
                        return str(val[0]).strip()
                    return str(val).strip()
            return str(resp).strip()
        if isinstance(resp, list) and len(resp) > 0:
            first = resp[0]
            if isinstance(first, dict):
                for k in ("generated_text", "text"):
                    if k in first and first[k]:
                        return str(first[k]).strip()
            return str(first).strip()
        return str(resp).strip()
    except Exception:
        return str(resp)

def query_with_huggingface(prompt: str, max_tokens: int = 300, temperature: float = 0.7, retries: int = 2) -> str:
    if hf_client is None:
        print("[HF] No HF client; skipping.")
        return ""
    full_prompt = f"User: {prompt}\nAssistant:"
    for attempt in range(retries + 1):
        try:
            resp = hf_client.text_generation(full_prompt, max_new_tokens=int(max_tokens), temperature=float(temperature))
            txt = parse_hf_response(resp)
            if txt and len(txt.strip()) > 50:
                return txt
            print(f"[HF] attempt {attempt+1}: short/empty ({len(txt)} chars)")
        except Exception as e:
            print("[HF] error:", e)
            time.sleep(1)
    print("[HF] all retries failed")
    return ""

# ------------------------
# Retrieval metrics (semantic matching)
# ------------------------
def evaluate_retrieval_precision_recall(retrieved_docs: List[str], ground_truth_contexts: List[str], k: int = 5) -> Dict[str, float]:
    if not ground_truth_contexts or not retrieved_docs:
        return {"precision@k": 0.0, "recall@k": 0.0}
    try:
        gt_emb = sbert.encode(ground_truth_contexts, convert_to_numpy=True)
        ret_emb = sbert.encode(retrieved_docs[:k], convert_to_numpy=True)
        sims = cosine_similarity(ret_emb, gt_emb).max(axis=1)
        relevant = sum(s > 0.7 for s in sims)
        precision = relevant / min(k, len(retrieved_docs))
        recall = relevant / len(ground_truth_contexts)
        return {"precision@k": precision, "recall@k": recall}
    except Exception as e:
        print("[RetrievalEval] error:", e)
        return {"precision@k": 0.0, "recall@k": 0.0}

# ------------------------
# ROUGE-L metric
# ------------------------
def rouge_l_score(pred: str, ref: str) -> float:
    try:
        if not pred or not ref:
            return 0.0
        res = rouge.score(ref, pred)
        # rouge.score returns dict with keys like 'rougeL'; value has .fmeasure
        val = None
        if isinstance(res, dict):
            # the rouge scorer returns {'rougeL': Score(...)}
            val = res.get("rougeL") or res.get("rouge-l") or res.get("rouge_l")
        if val is None:
            # if scorer returned object-like
            return 0.0
        return float(getattr(val, "fmeasure", 0.0))
    except Exception as e:
        print("[ROUGE] error:", e)
        return 0.0

# ------------------------
# Semantic similarity (SBERT cosine)
# ------------------------
def semantic_similarity_score(pred: str, refs: List[str]) -> float:
    try:
        if not pred or not refs:
            return 0.0
        pred_emb = sbert.encode([pred], convert_to_numpy=True)
        ref_embs = sbert.encode(refs, convert_to_numpy=True)
        sims = cosine_similarity(pred_emb, ref_embs)[0]
        return float(sims.max())
    except Exception as e:
        print("[SBERT] error:", e)
        return 0.0

# ------------------------
# Per-metric RAGAS evaluation (robust)
# ------------------------
def evaluate_ragas_per_metric(dataset: Dataset, metric_name: str) -> float:
    try:
        if metric_name not in ("context_precision", "context_recall"):
            return 0.0
        metric = {"context_precision": context_precision, "context_recall": context_recall}[metric_name]
        result = evaluate(dataset, metrics=[metric], raise_exceptions=False)
        # result may be dict-like or object-like
        score = None
        if isinstance(result, dict):
            score = result.get(metric_name) or result.get("scores", {}).get(metric_name)
        else:
            # try attribute access
            score = getattr(result, metric_name, None)
            if score is None:
                score = getattr(result, "metrics", {}).get(metric_name) if hasattr(result, "metrics") else None
        if score is None:
            return 0.0
        score_f = float(score)
        if math.isnan(score_f):
            return 0.0
        return score_f
    except Exception as e:
        print(f"[RAGAS {metric_name}] error:", e)
        return 0.0

# ------------------------
# Main evaluation routine
# ------------------------
def evaluate_model(model_name: str, query_func) -> Dict[str, Any]:
    print(f"\n=== Evaluating {model_name} ===")
    rows = []
    skipped = 0
    min_len = 50

    for item in TEST_DATA:
        base_query = item.get("query", "").strip()
        if not base_query:
            skipped += 1
            continue

        contexts = item.get("contexts") or []
        prompt = ("CONTEXT:\n" + "\n".join(contexts) + "\n\nUSER:\n" + base_query) if contexts else base_query

        generated = (query_func(prompt) or "").strip()
        if len(generated) < min_len:
            print(f"[{model_name}] generation too short ({len(generated)} chars) for query: {base_query[:80]}")
            skipped += 1
            continue

        ground_truth = item.get("ground_truth", "").strip()
        if len(ground_truth) < 10:
            print(f"[{model_name}] ground_truth too short, skipping")
            skipped += 1
            continue

        rows.append({
            "question": base_query,
            "answer": generated,
            "contexts": contexts,
            "ground_truths": [ground_truth],
            "reference": ground_truth
        })
        time.sleep(0.5)

    if not rows:
        print("[Eval] no valid rows to evaluate.")
        return {"model": model_name, "error": "no valid rows", "rows": [], "skipped": skipped}

    print("Sample row (first):")
    pprint.pprint(rows[0])

    ragas_dataset = Dataset.from_list(rows)

    ragas_scores = {}
    for m in ("context_precision", "context_recall"):
        ragas_scores[m] = evaluate_ragas_per_metric(ragas_dataset, m)

    rouge_scores = [rouge_l_score(r["answer"], r["reference"]) for r in rows]
    avg_rouge = sum(rouge_scores) / len(rouge_scores) if rouge_scores else 0.0

    sim_scores = [semantic_similarity_score(r["answer"], r["ground_truths"]) for r in rows]
    avg_sim = sum(sim_scores) / len(sim_scores) if sim_scores else 0.0

    avg_p = 0.0
    avg_r = 0.0
    for r in rows:
        m = evaluate_retrieval_precision_recall(r["contexts"], r["contexts"], k=5)
        avg_p += m["precision@k"]
        avg_r += m["recall@k"]
    avg_p /= len(rows)
    avg_r /= len(rows)

    return {
        "model": model_name,
        "ragas_scores": ragas_scores,
        "rouge_l_avg": avg_rouge,
        "semantic_similarity_avg": avg_sim,
        "precision@5": avg_p,
        "recall@5": avg_r,
        "rows_count": len(rows),
        "skipped": skipped,
        "examples": rows[:3]
    }

# ------------------------
# CLI main
# ------------------------
def _fmt_score(s: Optional[float]) -> float:
    try:
        if s is None:
            return 0.0
        sf = float(s)
        if math.isnan(sf):
            return 0.0
        return sf
    except Exception:
        return 0.0

def main():
    gemini_res = evaluate_model("Gemini", query_with_gemini)
    if hf_client:
        hf_res = evaluate_model("HuggingFace", query_with_huggingface)
    else:
        hf_res = {"model": "HuggingFace", "note": "HF client not configured", "skipped": 0, "ragas_scores": {}, "rouge_l_avg": 0.0, "semantic_similarity_avg": 0.0, "precision@5": 0.0, "recall@5": 0.0, "rows_count": 0}

    print("\n=== SUMMARY ===")
    for res in (gemini_res, hf_res):
        print(f"\nModel: {res.get('model','<unknown>')}")
        print("RAGAS Scores:")
        for m, s in res.get("ragas_scores", {}).items():
            print(f"  {m}: {_fmt_score(s):.3f}")
        print(f"ROUGE-L Avg: { _fmt_score(res.get('rouge_l_avg', 0.0)):.3f }")
        print(f"Semantic Similarity Avg: { _fmt_score(res.get('semantic_similarity_avg', 0.0)):.3f }")
        print(f"Precision@5: { _fmt_score(res.get('precision@5', 0.0)):.3f }")
        print(f"Recall@5: { _fmt_score(res.get('recall@5', 0.0)):.3f }")
        print(f"Rows evaluated: {res.get('rows_count', 0)}, skipped: {res.get('skipped', 0)}")
        if res.get("examples"):
            ex = res["examples"][0]
            print("\nExample Question:", ex["question"][:100] + "...")
            print("Answer (truncated):", (ex["answer"] or "").strip()[:200] + "...")
            print("Reference:", ex.get("reference", "")[:200] + "...")

if __name__ == "__main__":
    main()
```# filepath: d:\Project - Copy (2)\src\evaluate_rag_compare.py
"""
Fixed evaluation script for RAG + Gemini + HuggingFace comparison.

Usage: python -m src.evaluate_rag_compare
"""
import os
import math
import time
import warnings
import pprint
from typing import List, Dict, Any, Optional

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions
from huggingface_hub import InferenceClient

from datasets import Dataset
from ragas import evaluate
from ragas.metrics import context_precision, context_recall  # use only non-LLM metrics

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from rouge_score import rouge_scorer as _rouge_module

# Suppress noisy warnings
warnings.filterwarnings("ignore", message=".*numpy.*1.x.*2.x.*")
warnings.filterwarnings("ignore", message=".*RAGAS.*generate_prompt.*")

# ------------------------
# Configuration
# ------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise EnvironmentError("GEMINI_API_KEY not set. Export GEMINI_API_KEY in your environment.")
genai.configure(api_key=GEMINI_API_KEY)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# Fixed HF Model (fallback simple generator)
HF_MODEL = os.getenv("HF_MODEL", "gpt2")
HF_API_KEY = os.getenv("HF_API_KEY")  # optional

# init HF client
hf_client = None
try:
    hf_client = InferenceClient(model=HF_MODEL, token=HF_API_KEY)
    print(f"[HF] Using model: {HF_MODEL}")
except Exception as e:
    print("[HF] InferenceClient init failed:", e)
    hf_client = None

# Models for fallbacks
sbert = SentenceTransformer("all-MiniLM-L6-v2")
rouge = _rouge_module.RougeScorer(['rougeL'], use_stemmer=True)

# ------------------------
# Test dataset
# ------------------------
TEST_DATA = [
    {
        "query": "Create a 2000-calorie Indian veg diet plan for a 30-year-old male with low folate.",
        "contexts": [
            "Folate sources include lentils, spinach, and figs. These are key for red blood cell production.",
            "Recommended daily folate intake is 400 mcg."
        ],
        "ground_truth": "Breakfast: Lentil poha (high folate). Lunch: Spinach dal with brown rice. Dinner: Fig smoothie with tofu stir fry."
    },
    {
        "query": "Suggest a diet for hypertension in non-veg, high-activity female aged 40.",
        "contexts": [
            "Garlic and potassium-rich foods help control blood pressure.",
            "Limit sodium intake below 1500mg daily."
        ],
        "ground_truth": "Breakfast: Egg whites and oatmeal. Lunch: Grilled fish with greens. Dinner: Brown rice and garlic soup."
    }
]

# ------------------------
# Helpers: parse model responses
# ------------------------
def extract_gemini_text(response) -> str:
    try:
        if getattr(response, "text", None):
            return response.text.strip()
        if getattr(response, "candidates", None):
            for cand in response.candidates:
                if getattr(cand, "text", None):
                    return cand.text.strip()
                content = getattr(cand, "content", None)
                if content:
                    parts = getattr(content, "parts", None)
                    if parts:
                        for p in parts:
                            if getattr(p, "text", None):
                                return p.text.strip()
    except Exception:
        pass
    return ""

def query_with_gemini(prompt: str, max_tokens: int = 512, temperature: float = 0.7, retries: int = 2) -> str:
    full_prompt = f"<|im_start|>system\nYou are a helpful assistant. Respond concisely but completely.<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
    for attempt in range(retries + 1):
        try:
            gm = genai.GenerativeModel(GEMINI_MODEL)
            response = gm.generate_content(
                full_prompt,
                generation_config={"max_output_tokens": int(max_tokens), "temperature": float(temperature)}
            )
            txt = extract_gemini_text(response)
            if txt and len(txt.strip()) > 50:
                return txt
            print(f"[Gemini] attempt {attempt+1}: short/empty ({len(txt)} chars)")
        except google_exceptions.ResourceExhausted as e:
            print("[Gemini] ResourceExhausted:", e)
            time.sleep(2 ** attempt)
        except Exception as e:
            print("[Gemini] error:", e)
            time.sleep(1)
    print("[Gemini] all retries failed")
    return ""

def parse_hf_response(resp) -> str:
    try:
        if resp is None:
            return ""
        if isinstance(resp, dict):
            for k in ("generated_text", "text", "generated_texts"):
                if k in resp and resp[k]:
                    val = resp[k]
                    if isinstance(val, list):
                        return str(val[0]).strip()
                    return str(val).strip()
            return str(resp).strip()
        if isinstance(resp, list) and len(resp) > 0:
            first = resp[0]
            if isinstance(first, dict):
                for k in ("generated_text", "text"):
                    if k in first and first[k]:
                        return str(first[k]).strip()
            return str(first).strip()
        return str(resp).strip()
    except Exception:
        return str(resp)

def query_with_huggingface(prompt: str, max_tokens: int = 300, temperature: float = 0.7, retries: int = 2) -> str:
    if hf_client is None:
        print("[HF] No HF client; skipping.")
        return ""
    full_prompt = f"User: {prompt}\nAssistant:"
    for attempt in range(retries + 1):
        try:
            resp = hf_client.text_generation(full_prompt, max_new_tokens=int(max_tokens), temperature=float(temperature))
            txt = parse_hf_response(resp)
            if txt and len(txt.strip()) > 50:
                return txt
            print(f"[HF] attempt {attempt+1}: short/empty ({len(txt)} chars)")
        except Exception as e:
            print("[HF] error:", e)
            time.sleep(1)
    print("[HF] all retries failed")
    return ""

# ------------------------
# Retrieval metrics (semantic matching)
# ------------------------
def evaluate_retrieval_precision_recall(retrieved_docs: List[str], ground_truth_contexts: List[str], k: int = 5) -> Dict[str, float]:
    if not ground_truth_contexts or not retrieved_docs:
        return {"precision@k": 0.0, "recall@k": 0.0}
    try:
        gt_emb = sbert.encode(ground_truth_contexts, convert_to_numpy=True)
        ret_emb = sbert.encode(retrieved_docs[:k], convert_to_numpy=True)
        sims = cosine_similarity(ret_emb, gt_emb).max(axis=1)
        relevant = sum(s > 0.7 for s in sims)
        precision = relevant / min(k, len(retrieved_docs))
        recall = relevant / len(ground_truth_contexts)
        return {"precision@k": precision, "recall@k": recall}
    except Exception as e:
        print("[RetrievalEval] error:", e)
        return {"precision@k": 0.0, "recall@k": 0.0}

# ------------------------
# ROUGE-L metric
# ------------------------
def rouge_l_score(pred: str, ref: str) -> float:
    try:
        if not pred or not ref:
            return 0.0
        res = rouge.score(ref, pred)
        # rouge.score returns dict with keys like 'rougeL'; value has .fmeasure
        val = None
        if isinstance(res, dict):
            # the rouge scorer returns {'rougeL': Score(...)}
            val = res.get("rougeL") or res.get("rouge-l") or res.get("rouge_l")
        if val is None:
            # if scorer returned object-like
            return 0.0
        return float(getattr(val, "fmeasure", 0.0))
    except Exception as e:
        print("[ROUGE] error:", e)
        return 0.0

# ------------------------
# Semantic similarity (SBERT cosine)
# ------------------------
def semantic_similarity_score(pred: str, refs: List[str]) -> float:
    try:
        if not pred or not refs:
            return 0.0
        pred_emb = sbert.encode([pred], convert_to_numpy=True)
        ref_embs = sbert.encode(refs, convert_to_numpy=True)
        sims = cosine_similarity(pred_emb, ref_embs)[0]
        return float(sims.max())
    except Exception as e:
        print("[SBERT] error:", e)
        return 0.0

# ------------------------
# Per-metric RAGAS evaluation (robust)
# ------------------------
def evaluate_ragas_per_metric(dataset: Dataset, metric_name: str) -> float:
    try:
        if metric_name not in ("context_precision", "context_recall"):
            return 0.0
        metric = {"context_precision": context_precision, "context_recall": context_recall}[metric_name]
        result = evaluate(dataset, metrics=[metric], raise_exceptions=False)
        # result may be dict-like or object-like
        score = None
        if isinstance(result, dict):
            score = result.get(metric_name) or result.get("scores", {}).get(metric_name)
        else:
            # try attribute access
            score = getattr(result, metric_name, None)
            if score is None:
                score = getattr(result, "metrics", {}).get(metric_name) if hasattr(result, "metrics") else None
        if score is None:
            return 0.0
        score_f = float(score)
        if math.isnan(score_f):
            return 0.0
        return score_f
    except Exception as e:
        print(f"[RAGAS {metric_name}] error:", e)
        return 0.0

# ------------------------
# Main evaluation routine
# ------------------------
def evaluate_model(model_name: str, query_func) -> Dict[str, Any]:
    print(f"\n=== Evaluating {model_name} ===")
    rows = []
    skipped = 0
    min_len = 50

    for item in TEST_DATA:
        base_query = item.get("query", "").strip()
        if not base_query:
            skipped += 1
            continue

        contexts = item.get("contexts") or []
        prompt = ("CONTEXT:\n" + "\n".join(contexts) + "\n\nUSER:\n" + base_query) if contexts else base_query

        generated = (query_func(prompt) or "").strip()
        if len(generated) < min_len:
            print(f"[{model_name}] generation too short ({len(generated)} chars) for query: {base_query[:80]}")
            skipped += 1
            continue

        ground_truth = item.get("ground_truth", "").strip()
        if len(ground_truth) < 10:
            print(f"[{model_name}] ground_truth too short, skipping")
            skipped += 1
            continue

        rows.append({
            "question": base_query,
            "answer": generated,
            "contexts": contexts,
            "ground_truths": [ground_truth],
            "reference": ground_truth
        })
        time.sleep(0.5)

    if not rows:
        print("[Eval] no valid rows to evaluate.")
        return {"model": model_name, "error": "no valid rows", "rows": [], "skipped": skipped}

    print("Sample row (first):")
    pprint.pprint(rows[0])

    ragas_dataset = Dataset.from_list(rows)

    ragas_scores = {}
    for m in ("context_precision", "context_recall"):
        ragas_scores[m] = evaluate_ragas_per_metric(ragas_dataset, m)

    rouge_scores = [rouge_l_score(r["answer"], r["reference"]) for r in rows]
    avg_rouge = sum(rouge_scores) / len(rouge_scores) if rouge_scores else 0.0

    sim_scores = [semantic_similarity_score(r["answer"], r["ground_truths"]) for r in rows]
    avg_sim = sum(sim_scores) / len(sim_scores) if sim_scores else 0.0

    avg_p = 0.0
    avg_r = 0.0
    for r in rows:
        m = evaluate_retrieval_precision_recall(r["contexts"], r["contexts"], k=5)
        avg_p += m["precision@k"]
        avg_r += m["recall@k"]
    avg_p /= len(rows)
    avg_r /= len(rows)

    return {
        "model": model_name,
        "ragas_scores": ragas_scores,
        "rouge_l_avg": avg_rouge,
        "semantic_similarity_avg": avg_sim,
        "precision@5": avg_p,
        "recall@5": avg_r,
        "rows_count": len(rows),
        "skipped": skipped,
        "examples": rows[:3]
    }

# ------------------------
# CLI main
# ------------------------
def _fmt_score(s: Optional[float]) -> float:
    try:
        if s is None:
            return 0.0
        sf = float(s)
        if math.isnan(sf):
            return 0.0
        return sf
    except Exception:
        return 0.0

def main():
    gemini_res = evaluate_model("Gemini", query_with_gemini)
    if hf_client:
        hf_res = evaluate_model("HuggingFace", query_with_huggingface)
    else:
        hf_res = {"model": "HuggingFace", "note": "HF client not configured", "skipped": 0, "ragas_scores": {}, "rouge_l_avg": 0.0, "semantic_similarity_avg": 0.0, "precision@5": 0.0, "recall@5": 0.0, "rows_count": 0}

    print("\n=== SUMMARY ===")
    for res in (gemini_res, hf_res):
        print(f"\nModel: {res.get('model','<unknown>')}")
        print("RAGAS Scores:")
        for m, s in res.get("ragas_scores", {}).items():
            print(f"  {m}: {_fmt_score(s):.3f}")
        print(f"ROUGE-L Avg: { _fmt_score(res.get('rouge_l_avg', 0.0)):.3f }")
        print(f"Semantic Similarity Avg: { _fmt_score(res.get('semantic_similarity_avg', 0.0)):.3f }")
        print(f"Precision@5: { _fmt_score(res.get('precision@5', 0.0)):.3f }")
        print(f"Recall@5: { _fmt_score(res.get('recall@5', 0.0)):.3f }")
        print(f"Rows evaluated: {res.get('rows_count', 0)}, skipped: {res.get('skipped', 0)}")
        if res.get("examples"):
            ex = res["examples"][0]
            print("\nExample Question:", ex["question"][:100] + "...")
            print("Answer (truncated):", (ex["answer"] or "").strip()[:200] + "...")
            print("Reference:", ex.get("reference", "")[:200] + "...")

if __name__ == "__main__":
    main()