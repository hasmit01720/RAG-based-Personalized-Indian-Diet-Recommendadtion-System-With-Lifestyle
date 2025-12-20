"""
Flask server to expose RAG pipeline as HTTP endpoint.
Backend (Node.js) will POST profile data here and get back parsed_plan.
"""
import os
import json
from flask import Flask, request, jsonify
from src.rag_pipeline import (
    query_rag_diet,
    get_or_build_store,
    parse_diet_plan_to_json,
    calculate_metrics,
)

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False

# Load vector store once at startup
print("🔄 Loading vector store...")
try:
    store = get_or_build_store()
    print("✅ Vector store loaded")
except Exception as e:
    print(f"❌ Failed to load vector store: {e}")
    store = None

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "rag-api"})

@app.route("/rag/answer", methods=["POST"])
def rag_answer():
    """
    Endpoint to generate diet plan from profile.
    
    Expected body:
    {
      "profile": {
        "name": "Harsh",
        "age": 25,
        "height_cm": 159,
        "weight_kg": 35,
        "gender": "male",
        "diet_preference": "non-veg",
        "activity_level": "low",
        "health_goal": "muscle gain",
        "medical_conditions": "anxiety",
        "food_preferences": "spicy",
        "deficiency": "none"
      },
      "userId": "user-id",
      "sessionId": "session-123"
    }
    """
    try:
        if not store:
            return jsonify({"error": "Vector store not loaded"}), 503

        payload = request.get_json() or {}
        profile = payload.get("profile") or {}
        user_id = payload.get("userId")
        session_id = payload.get("sessionId", "")

        # Validate profile
        if not profile or not isinstance(profile, dict):
            return jsonify({"error": "profile object required"}), 400

        # Extract and normalize profile fields (same as backend query.js)
        name = profile.get("name", "User")
        age = float(profile.get("age", 30))
        height_cm = float(profile.get("height_cm", profile.get("height", 170)))
        weight_kg = float(profile.get("weight_kg", profile.get("weight", 70)))
        gender = profile.get("gender", "male").lower()
        diet_preference = profile.get("diet_preference", profile.get("preference", "veg")).lower()
        activity_level = profile.get("activity_level", "moderate").lower()
        health_goal = profile.get("health_goal", "maintain").lower()
        medical_conditions = profile.get("medical_conditions", "none")
        food_preferences = profile.get("food_preferences", "")
        vitamin_deficiency = profile.get("deficiency", profile.get("vitamin_deficiencies", "none"))

        # Calculate BMI and calories (same logic as backend)
        bmi = weight_kg / ((height_cm / 100) ** 2)
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + (5 if gender == "male" else -161)
        activity_multiplier = {"low": 1.2, "moderate": 1.55, "high": 1.725}.get(activity_level, 1.2)
        calories = bmr * activity_multiplier
        if health_goal == "weight loss":
            calories *= 0.8
        elif health_goal == "muscle gain":
            calories *= 1.2

        # Auto-generate query from profile (same as backend)
        auto_query = (
            f"Create a {int(calories)}-calorie Indian {diet_preference} 7-day diet plan for {name}, "
            f"{gender}, age {int(age)}, BMI {bmi:.2f}, activity {activity_level}, goal {health_goal}, "
            f"conditions {medical_conditions}, preferences '{food_preferences}', focusing on {vitamin_deficiency}."
        )

        print(f"\n[RAG API] generating plan for: {name}")
        print(f"[RAG API] query: {auto_query[:100]}...")

        # Query RAG
        result = query_rag_diet(auto_query, store, top_k=50, use_hybrid=True, use_multi_query=True)

        # Parse to JSON
        parsed_plan = parse_diet_plan_to_json(result["diet_plan"])

        # Return response (same shape as backend expects)
        return jsonify({
            "diet_plan": result["diet_plan"],
            "parsed_plan": parsed_plan,
            "sources": result["sources"],
            "chunks_used": result["chunks_used"],
            "model": "gemini-2.0-flash",
            "timestamp": result["timestamp"],
            "bmi": round(bmi, 2),
            "calories": int(calories),
            "userId": user_id,
            "sessionId": session_id,
        }), 200

    except Exception as err:
        print(f"[RAG API] error: {err}")
        return jsonify({
            "error": "generation_failed",
            "details": str(err),
        }), 500

if __name__ == "__main__":
    port = int(os.getenv("RAG_PORT", 8000))
    print(f"🚀 RAG API server starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)