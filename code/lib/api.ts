const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:3000";

export interface DietRequest {
  profile: {
    name: string;
    age: number;
    height_cm: number;
    weight_kg: number;
    gender: string;
    diet_preference: string;
    activity_level: string;
    health_goal: string;
    medical_conditions: string;
    food_preferences: string;
    deficiency?: string;
  };
  sessionId?: string;
}

export interface DietResponse {
  message: string;
  profileId: string;
  queryId: string;
  responseId: string;
  parsed_plan: { days: any[] };
  answer: string;
  sources: string[];
  chunks_used: number;
  latencyMs: number;
  bmi: number;
  calories: number;
}

export async function generateDietPlan(
  profile: any,
  token?: string
): Promise<DietResponse> {
  const request = {
    profile: {
      name: profile.name || "User",
      age: parseFloat(profile.age) || 30,
      height_cm: parseFloat(profile.height) || 170,
      weight_kg: parseFloat(profile.weight) || 70,
      gender: profile.gender || "male",
      diet_preference:
        profile.preference || profile.dietaryRestrictions || "veg",
      activity_level:
        profile.activity_level || profile.activityLevel || "moderate",
      health_goal: profile.health_goal || profile.healthGoals || "maintain",
      medical_conditions:
        profile.medical_conditions || profile.medicalConditions || "none",
      food_preferences:
        profile.food_preferences || profile.foodPreferences || "",
      deficiency: profile.deficiency || profile.vitamin_deficiencies || "none",
    },
    sessionId: profile.sessionId || "",
  };

  const headers: HeadersInit = {
    "Content-Type": "application/json",
  };

  // Get token from localStorage if not provided
  const authToken =
    token ||
    (typeof window !== "undefined" ? localStorage.getItem("authToken") : null);
  if (authToken) {
    headers["Authorization"] = `Bearer ${authToken}`;
  }

  const response = await fetch(`${API_BASE_URL}/api/v1/query`, {
    method: "POST",
    headers,
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response
      .json()
      .catch(() => ({ error: "Failed to generate diet plan" }));
    throw new Error(
      error.error || error.details || `HTTP error! status: ${response.status}`
    );
  }

  return response.json();
}
