# rag_pipeline.py
import os
import re
import time
import json
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime
from langchain_core.documents import Document

from src.data_loader import load_all_data
from src.embeddings import embed_documents, embed_text
from src.vector_store import VectorStore

# Google Gemini client
import google.generativeai as genai
from google.api_core import exceptions as google_exceptions

# ---------------------------
# Configuration
# ---------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise EnvironmentError("GEMINI_API_KEY not set. Please export GEMINI_API_KEY before running.")

genai.configure(api_key=GEMINI_API_KEY)

# Hardcoded model (change if you have a different available model)
MODEL_NAME = "models/gemini-2.5-flash-lite"
print(f"🔹 Using Gemini model: {MODEL_NAME}")

# ---------------------------
# Gemini generation util (robust)
# ---------------------------
def gemini_generate(
    prompt: str,
    max_output_tokens: int = 2048,
    temperature: float = 0.7,
    max_retries: int = 3,
    backoff_base: float = 1.0,
    model_name: Optional[str] = None,
) -> str:
    """
    Generate text using Gemini with retries and exponential backoff.
    Attempts to extract text from response.candidates if response.text is not present.
    Raises RuntimeError on failure.
    """
    model_to_use = model_name or MODEL_NAME
    attempt = 0
    tokens = int(max_output_tokens)
    last_exc = None

    while attempt <= max_retries:
        try:
            gm = genai.GenerativeModel(model_to_use)
            response = gm.generate_content(
                prompt,
                generation_config={"temperature": float(temperature), "max_output_tokens": tokens},
            )

            if hasattr(response, "text") and response.text:
                return response.text.strip()

            if hasattr(response, "candidates") and response.candidates:
                for cand in response.candidates:
                    content = getattr(cand, "content", None)
                    parts = getattr(content, "parts", None)
                    if parts:
                        for p in parts:
                            txt = getattr(p, "text", None)
                            if txt:
                                return txt.strip()

            # no text found, inspect finish reason for debugging
            finish = None
            try:
                finish = response.candidates[0].finish_reason
            except Exception:
                finish = None
            raise RuntimeError(f"No text parts returned. finish_reason={finish}")

        except google_exceptions.ResourceExhausted as rexc:
            last_exc = rexc
            wait = backoff_base * (2 ** attempt)
            print(f"[gemini_generate] ResourceExhausted. attempt={attempt} wait={wait:.1f}s. Reducing tokens and retrying.")
            time.sleep(wait)
            tokens = max(256, tokens // 2)
            attempt += 1
            continue

        except google_exceptions.NotFound as nf:
            # model isn't available for this key
            raise RuntimeError(f"Requested Gemini model not found/available for this key: {model_to_use}") from nf

        except Exception as e:
            last_exc = e
            if attempt < max_retries:
                wait = backoff_base * (2 ** attempt)
                print(f"[gemini_generate] transient error: {e}. retrying in {wait:.1f}s (attempt {attempt}).")
                time.sleep(wait)
                attempt += 1
                continue
            raise RuntimeError(f"Gemini generation failed after retries: {e}") from e

    raise RuntimeError(f"Gemini generation failed. Last exception: {last_exc}")

# ---------------------------
# Helper functions for RAG
# ---------------------------
def clean_context_text(text: str, max_lines: int = 400) -> str:
    """Keep readable lines, drop numeric-heavy lines."""
    if not text:
        return ""
    lines = text.splitlines()
    out = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        # skip lines dominated by digits or punctuation (likely raw CSV rows)
        digit_ratio = sum(c.isdigit() for c in s) / max(1, len(s))
        if digit_ratio > 0.6:
            continue
        out.append(s)
        if len(out) >= max_lines:
            break
    return "\n".join(out)

def generate_query_variations(original_query: str, num_variations: int = 3) -> List[str]:
    prompt = (
        f"Generate {num_variations} concise alternative phrasings (one per line) for this diet/nutrition query.\n"
        f"Original: {original_query}\nVariations:\n"
    )
    text = gemini_generate(prompt, max_output_tokens=200, temperature=0.5)
    variations = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(r'^[\d\-\.\)\s]+', '', s)
        if s and s.lower() != original_query.lower() and s not in variations:
            variations.append(s)
    return [original_query] + variations[:num_variations]

def reciprocal_rank_fusion(results_lists: List[List[Document]], k: int = 60) -> List[Document]:
    scores: Dict[str, Dict] = {}
    for res in results_lists:
        for rank, doc in enumerate(res, start=1):
            doc_id = doc.metadata.get("id") or str(hash(doc.page_content))
            if doc_id not in scores:
                scores[doc_id] = {"doc": doc, "score": 0.0}
            scores[doc_id]["score"] += 1.0 / (k + rank)
    fused = sorted(scores.values(), key=lambda x: x["score"], reverse=True)
    return [x["doc"] for x in fused]

# ---------------------------
# Index handling
# ---------------------------
def get_or_build_store(pdf_dir: str = "data/pdfs", csv_dir: str = "data/csvs") -> VectorStore:
    store = VectorStore()
    if os.path.exists(store.index_path) and os.path.exists(store.docs_path):
        print(" Loading existing vector index...")
        store.load()
    else:
        print(" Building vector index from data...")
        docs = load_all_data(pdf_dir, csv_dir)
        for d in docs:
            d.page_content = clean_context_text(d.page_content)
        embedded = embed_documents(docs)
        store.add_documents(embedded)
        store.save()
        print(f" Index built ({len(embedded)} docs).")
    return store

# ---------------------------
# Diet plan generation
# ---------------------------
def generate_diet_plan(query: str, context_docs: List[Document]) -> str:
    ctx = "\n\n".join(clean_context_text(d.page_content) for d in context_docs)
    # limit characters to avoid huge requests when quota limited
    max_chars = 200_000
    if len(ctx) > max_chars:
        ctx = ctx[:max_chars]

    prompt = (
        "You are a registered dietitian. Using ONLY the context below and the user request, "
        "produce a personalized 7-day Indian diet plan tailored to the specified preferences (e.g., vegetarian or non-vegetarian). "
        "For each of the 7 days, include Breakfast, Mid-morning Snack, Lunch, Evening Snack, and Dinner. "
        "For each meal, list food items (real names), approximate calories, and brief nutrition notes.\n\n"
        "CONTEXT:\n" + ctx + "\n\n"
        "USER REQUEST:\n" + query + "\n\n"
        "OUTPUT FORMAT (strictly):\n"
        "Day 1:\n"
        "Meal: Breakfast\n"
        "Food Items: [list items]\n"
        "Calories: [approx total]\n"
        "Nutrition Notes: [brief notes]\n\n"
        "Meal: Mid-morning Snack\n"
        "Food Items: [list items]\n"
        "Calories: [approx total]\n"
        "Nutrition Notes: [brief notes]\n\n"
        "[Repeat for Lunch, Evening Snack, Dinner]\n\n"
        "Day 2:\n"
        "[Repeat the same 5-meal structure]\n\n"
        "[Continue for Day 3 through Day 7, each with the full 5-meal structure]\n\n"
        "Do NOT include any commentary, sources, or the prompt. Produce exactly 7 day sections with 5 meals each as specified."
    )

    try:
        out = gemini_generate(prompt, max_output_tokens=2048, temperature=0.7)
        return out.strip()
    except RuntimeError as e:
        print(f"[generate_diet_plan] primary generation error: {e}. Retrying with reduced tokens.")
        out = gemini_generate(prompt, max_output_tokens=1024, temperature=0.7)
        return out.strip()

# ---------------------------
# RAG pipeline
# ---------------------------
def query_rag_diet(query: str, store: VectorStore, top_k: int = 50, use_hybrid: bool = True, use_multi_query: bool = True) -> Dict:
    print(f"\n Generating diet plan for query: {query}")
    variations = generate_query_variations(query, 3) if use_multi_query else [query]

    all_results: List[List[Document]] = []
    for v in variations:
        q_emb = np.pad(embed_text(v), (0, 512), "constant")
        if use_hybrid:
            docs = store.hybrid_search(v, q_emb, top_k)
        else:
            docs = [d for d, _ in store.vector_search(q_emb, top_k)]
        all_results.append(docs)

    fused = reciprocal_rank_fusion(all_results)
    selected = fused[:top_k]
    plan = generate_diet_plan(query, selected)

    # collect all unique sources in order (no limit)
    raw_sources = [d.metadata.get("source", "unknown") for d in selected]
    seen = set()
    sources_all = []
    for s in raw_sources:
        if s not in seen:
            seen.add(s)
            sources_all.append(s)

    chunks_used = len(selected)

    return {
        "diet_plan": plan,
        "sources": sources_all,
        "chunks_used": chunks_used,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

# ---------------------------
# Utilities: user input, metrics, output formatting
# ---------------------------

def prompt_user_parameters() -> Dict[str, str]:
    print("Enter your details for a personalized diet plan (press Enter to accept default):")
    params = {
        "name": input("Name: ").strip() or "User",
        "age": input("Age (years): ").strip() or "30",
        "height": input("Height (cm): ").strip() or "170",
        "weight": input("Weight (kg): ").strip() or "70",
        "gender": input("Gender (male/female): ").strip().lower() or "male",
        "preference": input("Diet preference (veg/non-veg): ").strip().lower() or "veg",
        "activity_level": input("Activity level (low/moderate/high): ").strip().lower() or "low",
        "health_goal": input("Health goal (weight loss/muscle gain/maintain): ").strip().lower() or "maintain",
        "medical_conditions": input("Medical conditions (e.g., diabetes, hypertension, thyroid): ").strip() or "none",
        "food_preferences": input("Food preferences (e.g., favorite cuisines, foods to avoid, spice tolerance): ").strip() or "Indian, no dairy, medium spice",
        "deficiency": input("Vitamin deficiency (e.g., low folate): ").strip() or "low folate",
    }
    # Validate activity level
    if params["activity_level"] not in ("low", "moderate", "high"):
        params["activity_level"] = "low"
    # Validate health goal
    if params["health_goal"] not in ("weight loss", "muscle gain", "maintain"):
        params["health_goal"] = "maintain"
    return params

def calculate_metrics(params: Dict[str, str]) -> Dict[str, float]:
    try:
        age = float(params["age"])
        h = float(params["height"])
        w = float(params["weight"])
        bmi = w / ((h / 100) ** 2)
        if params["gender"] == "male":
            bmr = 10 * w + 6.25 * h - 5 * age + 5
        else:
            bmr = 10 * w + 6.25 * h - 5 * age - 161
        # Adjust multiplier based on activity level
        activity_multiplier = {
            "low": 1.2,
            "moderate": 1.55,
            "high": 1.725
        }.get(params["activity_level"], 1.2)
        calories = bmr * activity_multiplier
        # Adjust for health goal
        if params["health_goal"] == "weight loss":
            calories *= 0.8
        elif params["health_goal"] == "muscle gain":
            calories *= 1.2
        return {"bmi": round(bmi, 2), "calories": round(calories, 0)}
    except Exception:
        return {"bmi": 22.0, "calories": 2000.0}

def pretty_print_diet_plan(plan_text: str):
    print("\n Personalized 7-Day Diet Plan:\n")
    plan_text = plan_text.replace("**", "").replace("```", "")
    # Split into day sections
    day_parts = re.split(r"\n(?=Day \d+:)", plan_text)
    for day_part in day_parts:
        day_part = day_part.strip()
        if not day_part:
            continue
        print("════════════════════════════════════")
        # Print header (first non-empty line) and then meal blocks (avoid printing whole day_part twice)
        lines = [ln for ln in day_part.splitlines() if ln.strip()]
        if not lines:
            continue
        header = lines[0]
        body = "\n".join(lines[1:]) if len(lines) > 1 else ""
        print(header)
        # Split and print meals (each starts with "Meal:")
        meal_blocks = re.split(r"(?=Meal:)", body)
        for mb in meal_blocks:
            mb = mb.strip()
            if mb:
                print(mb)
        print("════════════════════════════════════")

def parse_diet_plan_to_json(plan_text: str) -> Dict:
    plan_text = plan_text.replace("**", "").replace("```", "").strip()
    day_parts = re.split(r'(?i)(?=Day\s*\d+\s*[:\-])', plan_text)
    days = []
    for part in day_parts:
        part = part.strip()
        if not part:
            continue
        m = re.match(r'(?i)Day\s*(\d+)\s*[:\-]?\s*(.*)', part, flags=re.S)
        if m:
            day_num = int(m.group(1))
            body = m.group(2).strip()
        else:
            day_num = None
            body = part
        meal_blocks = re.split(r'(?i)(?=Meal\s*:)', body)
        meals = []
        for mb in meal_blocks:
            mb = mb.strip()
            if not mb:
                continue
            mm = re.match(r'(?i)Meal\s*:\s*([^\n]+)', mb)
            if mm:
                mn = mm.group(1).strip()
                mb_rest = mb[mm.end():].strip()
            else:
                lines = mb.splitlines()
                mn = lines[0].strip() if lines else "Meal"
                mb_rest = "\n".join(lines[1:]) if len(lines) > 1 else ""
            def extract_field(label: str) -> str:
                pat = rf'(?i){re.escape(label)}\s*:\s*(.+?)(?=(\n[A-Z][a-zA-Z\s]*:|\Z))'
                fm = re.search(pat, mb_rest, flags=re.S)
                return fm.group(1).strip() if fm else ""
            food_items = extract_field("Food Items")
            calories_text = extract_field("Calories")
            nutrition_notes = extract_field("Nutrition Notes")
            cal_value = None
            if calories_text:
                nm = re.search(r'(\d+(\.\d+)?)', calories_text)
                if nm:
                    try:
                        cal_value = float(nm.group(1))
                    except Exception:
                        cal_value = None
            meals.append({
                "meal": mn,
                "food_items": food_items,
                "calories": cal_value,
                "calories_text": calories_text,
                "nutrition_notes": nutrition_notes
            })
        days.append({"day": day_num, "meals": meals})
    return {"days": days}

def diet_plan_to_json_string(plan_text: str, indent: int = 2) -> str:
    return json.dumps(parse_diet_plan_to_json(plan_text), ensure_ascii=False, indent=indent)

def send_plan_to_backend(json_payload: Dict, url: str, headers: Optional[Dict] = None, timeout: int = 10) -> Dict:
    import requests
    headers = headers or {"Content-Type": "application/json"}
    r = requests.post(url, json=json_payload, headers=headers, timeout=timeout)
    r.raise_for_status()
    try:
        return r.json()
    except Exception:
        return {"status": "ok", "http_status": r.status_code, "text": r.text}

# ---------------------------
# Main
# ---------------------------
def main():
    """
    OLD CLI entry point (now deprecated).
    Use api_server.py for backend integration instead.
    """
    print("[DEPRECATED] main() is for CLI only. Use Flask API server via api_server.py")
    params = prompt_user_parameters()
    metrics = calculate_metrics(params)
    personalized_query = (
        f"Create a {metrics['calories']}-calorie Indian {params['preference']} 7-day diet plan for {params['name']}, "
        f"{params['gender']}, age {params['age']}, BMI {metrics['bmi']}, activity {params['activity_level']}, goal {params['health_goal']}, "
        f"conditions {params['medical_conditions']}, preferences '{params['food_preferences']}', focusing on {params['deficiency']}."
    )
    store = get_or_build_store()
    result = query_rag_diet(personalized_query, store)
    pretty_print_diet_plan(result["diet_plan"])

    # print number of chunks used and all sources
    print(f"\n Chunks used: {result.get('chunks_used', 0)}")
    print("\n Sources Used (all):")
    for s in result["sources"]:
        print(" -", s)
    print(f"\n Generated on: {result['timestamp']}")

    # --- NEW: parse to JSON and print for assurance ---
    try:
        parsed = parse_diet_plan_to_json(result["diet_plan"])
        # Full structured JSON
        print("\n Parsed plan (JSON):")
        print(diet_plan_to_json_string(result["diet_plan"], indent=2))
        # Also print the 'days' array only, as a JSON array
        print("\n Days array (JSON):")
        print(json.dumps(parsed.get("days", []), ensure_ascii=False, indent=2))
    except Exception as e:
        print("[JSON PARSE] failed:", e)

    # --- SEND to backend if BACKEND_URL set ---
    backend_url = os.getenv("BACKEND_URL")
    if backend_url:
        try:
            headers = {"Content-Type": "application/json"}
            api_key = os.getenv("BACKEND_API_KEY")
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            payload = {
                "user": params.get("name"),
                "query": personalized_query,
                "parsed_plan": parsed,
                "sources": result.get("sources", []),
                "chunks_used": result.get("chunks_used", 0),
                "timestamp": result.get("timestamp"),
            }
            resp = send_plan_to_backend(payload, backend_url, headers=headers)
            print("\n[BACKEND] response:", resp)
        except Exception as e:
            print("[SEND] failed:", e)

if __name__ == "__main__":
    # CLI entry point (for local testing only)
    main()