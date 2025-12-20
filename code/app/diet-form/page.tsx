"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { generateDietPlan, type DietResponse } from "@/lib/api";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Progress } from "@/components/ui/progress";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  ChevronRight,
  Heart,
  Utensils,
  Activity,
  TrendingUp,
  Target,
  Calendar,
  Award,
  Clock,
  ChefHat,
  Lightbulb,
  Star,
  Flame,
  User,
  Settings,
  Edit,
  Save,
  Plus,
  Trash2,
  Bell,
  Shield,
  History,
  LogOut,
  BarChart3,
} from "lucide-react";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  RadialBarChart,
  RadialBar,
  Legend,
  Tooltip,
} from "recharts";

interface HealthProfile {
  name: string;
  age: string;
  gender: string;
  height: string;
  weight: string;
  activityLevel: string;
  dietaryRestrictions: string;
  healthGoals: string;
  medicalConditions: string;
  foodPreferences: string;
  mealsPerDay: string;
  cookingTime: string;
  budget: string;
}

interface WeightEntry {
  date: string;
  weight: number;
  bmi: number;
}

interface UserSettings {
  notifications: {
    mealReminders: boolean;
    progressUpdates: boolean;
    weeklyReports: boolean;
  };
  privacy: {
    shareProgress: boolean;
    publicProfile: boolean;
  };
  preferences: {
    units: "metric" | "imperial";
    language: string;
    theme: "light" | "dark" | "auto";
  };
}

interface ParsedAIMeal {
  mealType: string;
  foodItems: string;
  calories: number;
  nutritionNotes: string;
}

interface DayMealPlan {
  day: string;
  meals: ParsedAIMeal[];
  totalCalories: number;
}

// function parseAIDietPlan(dietPlanText: string): ParsedAIMeal[] {
//   const meals: ParsedAIMeal[] = [];
//   const mealSections = dietPlanText
//     .split(/(?=Meal:)/)
//     .filter((s) => s.trim() && s.includes("Meal:"));

//   mealSections.forEach((section) => {
//     const lines = section
//       .split("\n")
//       .map((l) => l.trim())
//       .filter((l) => l && !l.startsWith("Sources:"));
//     if (lines.length === 0) return;

//     let mealType = "";
//     let foodItems = "";
//     let calories = 0;
//     let nutritionNotes = "";

//     for (let i = 0; i < lines.length; i++) {
//       const line = lines[i];
//       if (line.startsWith("Meal:")) {
//         mealType = line.replace("Meal:", "").trim();
//       } else if (line.startsWith("Food Items:")) {
//         foodItems = line.replace("Food Items:", "").trim();
//       } else if (line.startsWith("Calories:")) {
//         const calMatch = line.match(/Calories:\s*(\d+)/);
//         if (calMatch) calories = parseInt(calMatch[1], 10);
//       } else if (line.startsWith("Nutrition Notes:")) {
//         nutritionNotes = line.replace("Nutrition Notes:", "").trim();
//         for (let j = i + 1; j < lines.length; j++) {
//           const nextLine = lines[j];
//           if (
//             nextLine &&
//             !nextLine.match(/^(Meal:|Food Items:|Calories:|Sources:)/)
//           ) {
//             nutritionNotes += " " + nextLine;
//           } else {
//             break;
//           }
//         }
//       }
//     }

//     if (mealType && foodItems) {
//       meals.push({ mealType, foodItems, calories, nutritionNotes });
//     }
//   });

//   return meals;
// }
function parseAIDietPlan(dietPlanText: string): ParsedAIMeal[] {
  const meals: ParsedAIMeal[] = [];
  const mealSections = dietPlanText
    .split(/(?=Meal:)/i)
    .filter((s) => s.trim() && /Meal:/i.test(s));

  const calPatterns = [
    /Calories\s*[:\-]?\s*([\d,\.]+)\s*(?:kcal|cal)?/i,
    /Energy\s*[:\-]?\s*([\d,\.]+)\s*(?:kcal|cal)?/i,
    /([\d,\.]+)\s*(?:kcal|cal)\b/i,
    /Calories\s*[-–]\s*([\d,\.]+)/i,
    /\(([\d,\.]+)\s*(?:kcal|cal)\)/i,
  ];

  mealSections.forEach((section) => {
    const lines = section
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("Sources:"));
    if (lines.length === 0) return;

    let mealType = "";
    let foodItems = "";
    let calories = 0;
    let nutritionNotes = "";

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (/^Meal\s*[:\-]/i.test(line)) {
        mealType = line.replace(/^Meal\s*[:\-]\s*/i, "").trim();
      } else if (/^Food Items\s*[:\-]/i.test(line)) {
        foodItems = line.replace(/^Food Items\s*[:\-]\s*/i, "").trim();
      } else if (/^Calories\s*[:\-]/i.test(line) || /kcal|cal/i.test(line)) {
        // try multiple patterns to capture number + optional unit
        for (const p of calPatterns) {
          const m = line.match(p);
          if (m && m[1]) {
            const num = m[1].replace(/,/g, "");
            calories = Math.round(parseFloat(num) || 0);
            break;
          }
        }
        // fallback: any number in line
        if (!calories) {
          const fallback = line.match(/(\d{2,5})/);
          if (fallback) calories = parseInt(fallback[1], 10);
        }
      } else if (/^Nutrition Notes\s*[:\-]/i.test(line)) {
        nutritionNotes = line
          .replace(/^Nutrition Notes\s*[:\-]\s*/i, "")
          .trim();
        for (let j = i + 1; j < lines.length; j++) {
          const nextLine = lines[j];
          if (
            nextLine &&
            !nextLine.match(/^(Meal:|Food Items:|Calories:|Sources:)/i)
          ) {
            nutritionNotes += " " + nextLine;
          } else {
            break;
          }
        }
      }
    }

    // If calories still 0, try to find a calorie value anywhere inside section
    if (!calories) {
      for (const p of calPatterns) {
        const m = section.match(p);
        if (m && m[1]) {
          const num = m[1].replace(/,/g, "");
          calories = Math.round(parseFloat(num) || 0);
          break;
        }
      }
    }

    if (mealType && foodItems) {
      meals.push({ mealType, foodItems, calories, nutritionNotes });
    }
  });

  return meals;
}

function getTodayMeals(dietPlanText: string): ParsedAIMeal[] {
  // Extract Day 1 (today's meals)
  const dayOneMatch = dietPlanText.match(/Day 1[^]*?(?=Day 2|$)/i);

  if (dayOneMatch) {
    return parseAIDietPlan(dayOneMatch[0]);
  }

  // Fallback: if no day structure, return all meals as today
  return parseAIDietPlan(dietPlanText);
}

function parse7DayPlan(dietPlanText: string): DayMealPlan[] {
  const dayPlan: DayMealPlan[] = [];
  const dayNames = [
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
  ];

  // Get today's day of week (0 = Sunday, 1 = Monday, etc.)
  const today = new Date();
  const todayDayIndex = today.getDay();

  // Parse Day 1 through Day 7 and map to actual days of the week
  for (let i = 1; i <= 7; i++) {
    const dayPattern = new RegExp(`Day ${i}[^]*?(?=Day ${i + 1}|$)`, "i");
    const daySection = dietPlanText.match(dayPattern);

    if (daySection && daySection[0].includes("Meal:")) {
      const meals = parseAIDietPlan(daySection[0]);
      if (meals.length > 0) {
        const totalCalories = meals.reduce(
          (sum, meal) => sum + meal.calories,
          0
        );

        // Calculate actual day: Day 1 is today
        const offset = i - 1;
        const actualDayIndex = (todayDayIndex + offset) % 7;
        const dayName = dayNames[actualDayIndex];

        // Add date to be more descriptive
        const dateForDay = new Date(today);
        dateForDay.setDate(dateForDay.getDate() + offset);
        const dateString = dateForDay.toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
        });

        dayPlan.push({
          day: `${dayName} (${dateString})`,
          meals,
          totalCalories,
        });
      }
    }
  }

  // If no structured days found, repeat the single day's plan across 7 days
  if (dayPlan.length === 0) {
    const meals = parseAIDietPlan(dietPlanText);
    if (meals.length > 0) {
      const totalCalories = meals.reduce((sum, meal) => sum + meal.calories, 0);
      for (let i = 0; i < 7; i++) {
        const offset = i;
        const actualDayIndex = (todayDayIndex + offset) % 7;
        const dayName = dayNames[actualDayIndex];

        const dateForDay = new Date(today);
        dateForDay.setDate(dateForDay.getDate() + offset);
        const dateString = dateForDay.toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
        });

        dayPlan.push({
          day: `${dayName} (${dateString})`,
          meals: [...meals], // Copy to avoid reference issues
          totalCalories,
        });
      }
    }
  }

  return dayPlan;
}

function getMealTime(mealType: string): string {
  const timeMap: Record<string, string> = {
    Breakfast: "7:00 AM",
    "Mid-morning Snack": "10:00 AM",
    Lunch: "1:00 PM",
    "Evening Snack": "4:00 PM",
    Dinner: "7:30 PM",
    Snack: "4:00 PM",
  };
  return timeMap[mealType] || "TBD";
}

function getMealBadgeType(mealType: string): string {
  if (mealType.toLowerCase().includes("breakfast")) return "Breakfast";
  if (mealType.toLowerCase().includes("lunch")) return "Lunch";
  if (mealType.toLowerCase().includes("dinner")) return "Dinner";
  if (mealType.toLowerCase().includes("snack")) return "Snacks";
  return mealType;
}

function generatePersonalizedTips(profile: HealthProfile): string[] {
  const tips = [];

  if (profile.healthGoals === "weight-loss") {
    tips.push("Focus on portion control and include more fiber-rich foods");
    tips.push("Drink warm water with lemon before meals to boost metabolism");
  }

  if (profile.healthGoals === "diabetes") {
    tips.push("Choose low glycemic index foods like quinoa and brown rice");
    tips.push("Include bitter gourd and fenugreek in your diet regularly");
  }

  if (
    profile.activityLevel === "active" ||
    profile.activityLevel === "very-active"
  ) {
    tips.push("Increase protein intake to support muscle recovery");
    tips.push("Have a post-workout snack within 30 minutes of exercise");
  }

  if (profile.medicalConditions.toLowerCase().includes("hypertension")) {
    tips.push("Reduce sodium intake and include potassium-rich foods");
    tips.push("Practice deep breathing and meditation to manage stress");
  }

  tips.push("Stay hydrated with 8-10 glasses of water daily");
  tips.push(
    "Include turmeric and ginger in your meals for anti-inflammatory benefits"
  );

  return tips;
}

export default function PersonalizedDietApp() {
  const [currentStep, setCurrentStep] = useState(0);
  const [showDashboard, setShowDashboard] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [dietResponse, setDietResponse] = useState<DietResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  const [healthProfile, setHealthProfile] = useState<HealthProfile>({
    name: "",
    age: "",
    gender: "",
    height: "",
    weight: "",
    activityLevel: "",
    dietaryRestrictions: "",
    healthGoals: "",
    medicalConditions: "",
    foodPreferences: "",
    mealsPerDay: "",
    cookingTime: "",
    budget: "",
  });

  const steps = [
    "Personal Info",
    "Physical & Lifestyle",
    "Health Goals",
    "Food Preferences",
  ];

  const handleInputChange = (field: keyof HealthProfile, value: string) => {
    setHealthProfile((prev) => ({ ...prev, [field]: value }));
  };

  const nextStep = async () => {
    if (currentStep < steps.length - 1) {
      setCurrentStep(currentStep + 1);
    } else {
      setIsLoading(true);
      setError(null);
      try {
        const profileData = {
          name: healthProfile.name,
          age: healthProfile.age,
          height: healthProfile.height,
          weight: healthProfile.weight,
          gender: healthProfile.gender,
          preference: healthProfile.dietaryRestrictions,
          activity_level: healthProfile.activityLevel,
          meals_per_day: healthProfile.mealsPerDay,
          cooking_time: healthProfile.cookingTime,
          budget: healthProfile.budget,
          health_goal: healthProfile.healthGoals,
          medical_conditions: healthProfile.medicalConditions || "none",
          food_preferences: healthProfile.foodPreferences || "",
          deficiency: "none",
        };
        const response = await generateDietPlan(profileData);
        setDietResponse(response);
        setShowDashboard(true);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to generate diet plan"
        );
      } finally {
        setIsLoading(false);
      }
    }
  };

  const prevStep = () => {
    if (currentStep > 0) {
      setCurrentStep(currentStep - 1);
    }
  };

  if (showDashboard && dietResponse) {
    return (
      <DietDashboard
        healthProfile={healthProfile}
        dietResponse={dietResponse}
        router={router}
      />
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-card to-muted">
      <div className="container mx-auto px-4 py-8">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="flex items-center justify-center gap-2 mb-4">
            <Utensils className="h-8 w-8 text-primary" />
            <h1 className="text-3xl font-bold text-foreground">NutriWise</h1>
          </div>
          <p className="text-muted-foreground text-lg">
            Personalized Indian Diet Recommendations for Your Health Journey
          </p>
        </div>

        {/* Progress Bar */}
        <div className="max-w-2xl mx-auto mb-8">
          <div className="flex justify-between text-sm text-muted-foreground mb-2">
            <span>
              Step {currentStep + 1} of {steps.length}
            </span>
            <span>
              {Math.round(((currentStep + 1) / steps.length) * 100)}% Complete
            </span>
          </div>
          <Progress
            value={((currentStep + 1) / steps.length) * 100}
            className="h-2"
          />
          <div className="flex justify-between mt-2">
            {steps.map((step, index) => (
              <span
                key={step}
                className={`text-xs ${
                  index <= currentStep
                    ? "text-primary font-medium"
                    : "text-muted-foreground"
                }`}
              >
                {step}
              </span>
            ))}
          </div>
        </div>

        {/* Questionnaire Form */}
        <Card className="max-w-2xl mx-auto">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Heart className="h-5 w-5 text-primary" />
              {steps[currentStep]}
            </CardTitle>
            <CardDescription>
              Help us understand your health profile to create the perfect diet
              plan
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {currentStep === 0 && (
              <div className="space-y-4">
                <div>
                  <Label htmlFor="name">Full Name</Label>
                  <Input
                    id="name"
                    value={healthProfile.name}
                    onChange={(e) => handleInputChange("name", e.target.value)}
                    placeholder="Enter your full name"
                  />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <Label htmlFor="age">Age</Label>
                    <Input
                      id="age"
                      type="number"
                      value={healthProfile.age}
                      onChange={(e) => handleInputChange("age", e.target.value)}
                      placeholder="25"
                    />
                  </div>
                  <div>
                    <Label>Gender</Label>
                    <RadioGroup
                      value={healthProfile.gender}
                      onValueChange={(value) =>
                        handleInputChange("gender", value)
                      }
                      className="flex gap-6 mt-2"
                    >
                      <div className="flex items-center space-x-2">
                        <RadioGroupItem value="male" id="male" />
                        <Label htmlFor="male">Male</Label>
                      </div>
                      <div className="flex items-center space-x-2">
                        <RadioGroupItem value="female" id="female" />
                        <Label htmlFor="female">Female</Label>
                      </div>
                      <div className="flex items-center space-x-2">
                        <RadioGroupItem value="other" id="other" />
                        <Label htmlFor="other">Other</Label>
                      </div>
                    </RadioGroup>
                  </div>
                </div>
              </div>
            )}

            {/* Combined Physical & Lifestyle step */}
            {currentStep === 1 && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <Label htmlFor="height">Height (cm)</Label>
                    <Input
                      id="height"
                      type="number"
                      value={healthProfile.height}
                      onChange={(e) =>
                        handleInputChange("height", e.target.value)
                      }
                      placeholder="170"
                    />
                  </div>
                  <div>
                    <Label htmlFor="weight">Weight (kg)</Label>
                    <Input
                      id="weight"
                      type="number"
                      value={healthProfile.weight}
                      onChange={(e) =>
                        handleInputChange("weight", e.target.value)
                      }
                      placeholder="65"
                    />
                  </div>
                </div>

                <div>
                  <Label>Activity Level</Label>
                  <Select
                    value={healthProfile.activityLevel}
                    onValueChange={(value) =>
                      handleInputChange("activityLevel", value)
                    }
                  >
                    <SelectTrigger>
                      <SelectValue placeholder="Select your activity level" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="low">
                        Sedentary (Little to no exercise)
                      </SelectItem>
                      <SelectItem value="light">Low</SelectItem>
                      <SelectItem value="moderate">Moderate</SelectItem>
                      <SelectItem value="high">High</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>
            )}

            {/* Health Goals step moved to index 2 */}
            {currentStep === 2 && (
              <div className="space-y-4">
                <div>
                  <Label>Health Goals</Label>
                  <Select
                    value={healthProfile.healthGoals}
                    onValueChange={(value) =>
                      handleInputChange("healthGoals", value)
                    }
                  >
                    <SelectTrigger>
                      <SelectValue placeholder="Select your primary health goal" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="weight-loss">Weight Loss</SelectItem>
                      <SelectItem value="weight-gain">Weight Gain</SelectItem>
                      <SelectItem value="muscle-gain">Muscle Gain</SelectItem>
                      <SelectItem value="maintain">Weight Maintain</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <Label htmlFor="medical">Medical Conditions (if any)</Label>
                  <Textarea
                    id="medical"
                    value={healthProfile.medicalConditions}
                    onChange={(e) =>
                      handleInputChange("medicalConditions", e.target.value)
                    }
                    placeholder="Diabetes, hypertension, thyroid issues, etc."
                    rows={3}
                  />
                </div>
                <div>
                  <Label htmlFor="restrictions">Dietary Restrictions</Label>
                  <Textarea
                    id="restrictions"
                    value={healthProfile.dietaryRestrictions}
                    onChange={(e) =>
                      handleInputChange("dietaryRestrictions", e.target.value)
                    }
                    placeholder="Vegetarian, vegan, gluten-free, lactose intolerant, etc."
                    rows={3}
                  />
                </div>
              </div>
            )}

            {/* Food Preferences remains at index 3 */}
            {currentStep === 3 && (
              <div className="space-y-4">
                <div>
                  <Label htmlFor="preferences">Food Preferences</Label>
                  <Textarea
                    id="preferences"
                    value={healthProfile.foodPreferences}
                    onChange={(e) =>
                      handleInputChange("foodPreferences", e.target.value)
                    }
                    placeholder="Favorite cuisines, foods you love/hate, spice tolerance, etc."
                    rows={4}
                  />
                </div>
              </div>
            )}

            <div className="flex justify-between pt-6">
              <Button
                variant="outline"
                onClick={prevStep}
                disabled={currentStep === 0}
              >
                Previous
              </Button>
              <div className="flex flex-col gap-2">
                {error && (
                  <div className="text-sm text-destructive text-center">
                    {error}
                  </div>
                )}
                <Button
                  onClick={nextStep}
                  disabled={isLoading}
                  className="flex items-center gap-2"
                >
                  {isLoading
                    ? "Generating..."
                    : currentStep === steps.length - 1
                    ? "Generate My Diet Plan"
                    : "Next"}
                  {!isLoading && <ChevronRight className="h-4 w-4" />}
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function DietDashboard({
  healthProfile,
  dietResponse,
}: {
  healthProfile: HealthProfile;
  dietResponse: DietResponse;
}) {
  const todaysMeals = getTodayMeals(dietResponse.answer || "");
  const sevenDayPlan = parse7DayPlan(dietResponse.answer || "");

  const height = Number.parseFloat(healthProfile.height) / 100;
  const weight = Number.parseFloat(healthProfile.weight);
  const bmi = weight / (height * height);

  const age = Number.parseFloat(healthProfile.age);
  let bmr = 0;
  if (healthProfile.gender === "male") {
    bmr =
      88.362 +
      13.397 * weight +
      4.799 * Number.parseFloat(healthProfile.height) -
      5.677 * age;
  } else {
    bmr =
      447.593 +
      9.247 * weight +
      3.098 * Number.parseFloat(healthProfile.height) -
      4.33 * age;
  }

  const activityMultipliers: Record<string, number> = {
    low: 1.2,
    light: 1.375,
    moderate: 1.55,
    high: 1.725,
    "very-active": 1.9,
  };

  const dailyCalories = Math.round(
    bmr * (activityMultipliers[healthProfile.activityLevel] || 1.2)
  );

  const nutritionData = [
    { name: "Protein", value: 25, fill: "var(--color-chart-1)" },
    { name: "Carbs", value: 45, fill: "var(--color-chart-2)" },
    { name: "Fats", value: 20, fill: "var(--color-chart-3)" },
    { name: "Fiber", value: 10, fill: "var(--color-chart-4)" },
  ];

  // ✅ REPLACE THIS hardcoded data
  // const weeklyProgressData = [
  //   { day: "Mon", calories: 1850, target: dailyCalories },
  //   { day: "Tue", calories: 1920, target: dailyCalories },
  //   { day: "Wed", calories: 2100, target: dailyCalories },
  //   { day: "Thu", calories: 1780, target: dailyCalories },
  //   { day: "Fri", calories: 1950, target: dailyCalories },
  //   { day: "Sat", calories: 2200, target: dailyCalories },
  //   { day: "Sun", calories: 1890, target: dailyCalories },
  // ];

  // ✅ WITH THIS dynamic data from parsed meals
  const weeklyProgressData = sevenDayPlan.map((day, index) => ({
    day: day.day.split(" ")[0].substring(0, 3), // "Monday (Jan 17)" → "Mon"
    calories: day.totalCalories,
    target: dailyCalories,
  }));

  // const healthMetricsData = [
  //   { name: "Hydration", value: 85, fill: "var(--color-chart-1)" },
  //   { name: "Sleep Quality", value: 72, fill: "var(--color-chart-2)" },
  //   { name: "Energy Level", value: 90, fill: "var(--color-chart-3)" },
  //   { name: "Mood", value: 88, fill: "var(--color-chart-4)" },
  // ];

  const [currentView, setCurrentView] = useState("dashboard");
  const [personalizedTips] = useState<string[]>(() =>
    generatePersonalizedTips(healthProfile)
  );
  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [editedProfile, setEditedProfile] =
    useState<HealthProfile>(healthProfile);
  const [newWeight, setNewWeight] = useState("");
  const [weightHistory, setWeightHistory] = useState<WeightEntry[]>([
    {
      date: new Date(Date.now() - 30 * 24 * 60 * 60 * 1000)
        .toISOString()
        .split("T")[0],
      weight: parseFloat(healthProfile.weight) + 2,
      bmi: bmi + 0.7,
    },
    {
      date: new Date(Date.now() - 20 * 24 * 60 * 60 * 1000)
        .toISOString()
        .split("T")[0],
      weight: parseFloat(healthProfile.weight) + 1.5,
      bmi: bmi + 0.5,
    },
    {
      date: new Date(Date.now() - 10 * 24 * 60 * 60 * 1000)
        .toISOString()
        .split("T")[0],
      weight: parseFloat(healthProfile.weight) + 0.5,
      bmi: bmi + 0.2,
    },
    {
      date: new Date().toISOString().split("T")[0],
      weight: parseFloat(healthProfile.weight),
      bmi: bmi,
    },
  ]);
  const [userSettings, setUserSettings] = useState<UserSettings>({
    notifications: {
      mealReminders: true,
      progressUpdates: true,
      weeklyReports: false,
    },
    privacy: {
      shareProgress: false,
      publicProfile: false,
    },
    preferences: {
      units: "metric",
      language: "English",
      theme: "auto",
    },
  });

  const handleProfileSave = () => {
    setIsEditingProfile(false);
  };

  const addWeightEntry = () => {
    if (newWeight) {
      const height = Number.parseFloat(editedProfile.height) / 100;
      const weightNum = Number.parseFloat(newWeight);
      const newBmi = weightNum / (height * height);

      const newEntry: WeightEntry = {
        date: new Date().toISOString().split("T")[0],
        weight: weightNum,
        bmi: Number.parseFloat(newBmi.toFixed(1)),
      };

      setWeightHistory([...weightHistory, newEntry]);
      setNewWeight("");
    }
  };

  const handleSettingChange = (
    category: keyof UserSettings,
    setting: string,
    value: boolean | string
  ) => {
    setUserSettings((prev) => ({
      ...prev,
      [category]: {
        ...prev[category],
        [setting]: value,
      },
    }));
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-card to-muted">
      <div className="container mx-auto px-4 py-8">
        {/* Header */}
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="text-3xl font-bold text-foreground">
              Welcome, {healthProfile.name}!
            </h1>
            <p className="text-muted-foreground">
              Your personalized Indian diet dashboard
            </p>
          </div>
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2">
              <Utensils className="h-8 w-8 text-primary" />
              <span className="text-2xl font-bold text-primary">NutriWise</span>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <Tabs
          value={currentView}
          onValueChange={setCurrentView}
          className="mb-8"
        >
          <TabsList className="grid w-full grid-cols-5">
            <TabsTrigger value="dashboard">Dashboard</TabsTrigger>
            <TabsTrigger value="meal-plan">Today's Plan</TabsTrigger>
            <TabsTrigger value="weekly">7-Day Plan</TabsTrigger>
            <TabsTrigger value="profile">Profile</TabsTrigger>
            <TabsTrigger value="settings">Settings</TabsTrigger>
          </TabsList>

          <TabsContent value="dashboard" className="space-y-8">
            {/* Stats Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              <Card>
                <CardContent className="p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-muted-foreground">BMI</p>
                      <p className="text-2xl font-bold">{bmi.toFixed(1)}</p>
                      <p className="text-xs text-muted-foreground">
                        {bmi < 18.5
                          ? "Underweight"
                          : bmi < 25
                          ? "Normal"
                          : bmi < 30
                          ? "Overweight"
                          : "Obese"}
                      </p>
                    </div>
                    <Activity className="h-8 w-8 text-chart-1" />
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-muted-foreground">
                        Daily Calories
                      </p>
                      <p className="text-2xl font-bold">{dailyCalories}</p>
                      <p className="text-xs text-muted-foreground">
                        Recommended
                      </p>
                    </div>
                    <Utensils className="h-8 w-8 text-chart-2" />
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-muted-foreground">Goal</p>
                      <p className="text-lg font-bold capitalize">
                        {healthProfile.healthGoals.replace("-", " ")}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Primary focus
                      </p>
                    </div>
                    <Heart className="h-8 w-8 text-chart-3" />
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-muted-foreground">Activity</p>
                      <p className="text-lg font-bold capitalize">
                        {healthProfile.activityLevel.replace("-", " ")}
                      </p>
                      <p className="text-xs text-muted-foreground">Level</p>
                    </div>
                    <Activity className="h-8 w-8 text-chart-4" />
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Progress Charts */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <TrendingUp className="h-5 w-5 text-primary" />
                    Weekly Progress
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <ResponsiveContainer width="100%" height={300}>
                    <LineChart data={weeklyProgressData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="day" />
                      <YAxis />
                      <Tooltip />
                      <Line
                        type="monotone"
                        dataKey="calories"
                        stroke="var(--color-chart-1)"
                        activeDot={{ r: 8 }}
                      />
                      <Line
                        type="monotone"
                        dataKey="target"
                        stroke="var(--color-chart-2)"
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card>
                {/* <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Award className="h-5 w-5 text-primary" />
                    Health Metrics
                  </CardTitle>
                </CardHeader> */}
                <CardContent>
                  {/* <div className="grid grid-cols-2 gap-4">
                    {healthMet  ricsData.map((metric, index) => (
                      <div
                        key={index}
                        className="flex items-center justify-between p-4 bg-muted rounded"
                      >
                        <span className="text-sm font-medium">
                          {metric.name}
                        </span>
                        <div className="flex items-center gap-2">
                          <span className="text-lg font-bold">
                            {metric.value}%
                          </span>
                          <div className="w-20 h-2 bg-muted rounded-full">
                            <div
                              className="h-full bg-primary rounded-full"
                              style={{
                                width: `${metric.value}%`,
                                maxWidth: "100%",
                              }}
                            />
                          </div>
                        </div>
                      </div>
                    ))}
                  </div> */}
                </CardContent>
              </Card>
            </div>

            {/* REMOVED: 7-Day Meal Plan Preview - This section was removed */}
          </TabsContent>

          {/* TODAY'S PLAN TAB - Only shows today's meals */}
          <TabsContent value="meal-plan" className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Calendar className="h-5 w-5 text-primary" />
                  Today's Meal Plan
                </CardTitle>
                <CardDescription>
                  {new Date().toLocaleDateString("en-US", {
                    weekday: "long",
                    year: "numeric",
                    month: "long",
                    day: "numeric",
                  })}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {todaysMeals.length > 0 ? (
                  <>
                    {todaysMeals.map((meal, index) => (
                      <div
                        key={index}
                        className="border rounded-lg p-4 hover:bg-muted/50 transition"
                      >
                        <div className="flex items-start justify-between mb-2">
                          <div>
                            <h3 className="font-semibold flex items-center gap-2">
                              <Badge variant="outline">
                                {getMealBadgeType(meal.mealType)}
                              </Badge>
                              {meal.mealType}
                            </h3>
                            <p className="text-sm text-muted-foreground mt-1">
                              {getMealTime(meal.mealType)}
                            </p>
                          </div>
                          <span className="text-sm font-medium text-primary">
                            {meal.calories} cal
                          </span>
                        </div>
                        <p className="text-sm mb-2">{meal.foodItems}</p>
                        {meal.nutritionNotes && (
                          <p className="text-xs text-muted-foreground italic">
                            💡 {meal.nutritionNotes}
                          </p>
                        )}
                      </div>
                    ))}
                    <div className="border-t pt-4 mt-4">
                      <p className="text-sm font-medium">
                        Total Daily Calories:{" "}
                        <span className="text-lg text-primary">
                          {todaysMeals.reduce((sum, m) => sum + m.calories, 0)}{" "}
                          cal
                        </span>
                      </p>
                    </div>
                  </>
                ) : (
                  <p className="text-muted-foreground text-center py-8">
                    No meals found for today
                  </p>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* 7-DAY PLAN TAB - Shows full week breakdown */}
          <TabsContent value="weekly" className="space-y-6">
            {sevenDayPlan.length > 0 ? (
              sevenDayPlan.map((dayPlan, dayIndex) => (
                <Card key={dayIndex}>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Calendar className="h-5 w-5 text-primary" />
                      {dayPlan.day}
                    </CardTitle>
                    <CardDescription>
                      Total calories: {dayPlan.totalCalories} cal
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    {dayPlan.meals.length > 0 ? (
                      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                        {dayPlan.meals.map((meal, mealIndex) => (
                          <div
                            key={mealIndex}
                            className="border rounded-lg p-4 hover:bg-muted/50 transition"
                          >
                            <div className="flex items-start justify-between mb-2">
                              <div>
                                <h4 className="font-semibold flex items-center gap-2">
                                  <Badge variant="outline" className="text-xs">
                                    {getMealBadgeType(meal.mealType)}
                                  </Badge>
                                </h4>
                                <p className="text-xs text-muted-foreground mt-1">
                                  {getMealTime(meal.mealType)}
                                </p>
                              </div>
                              <span className="text-sm font-medium text-primary">
                                {meal.calories} cal
                              </span>
                            </div>
                            <p className="text-sm mb-2">{meal.foodItems}</p>
                            {meal.nutritionNotes && (
                              <p className="text-xs text-muted-foreground italic">
                                💡 {meal.nutritionNotes}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-muted-foreground text-center py-4">
                        No meals planned for {dayPlan.day}
                      </p>
                    )}
                  </CardContent>
                </Card>
              ))
            ) : (
              <Card>
                <CardContent className="p-8 text-center text-muted-foreground">
                  No 7-day plan available. Please ensure your diet plan includes
                  day-wise breakdown.
                </CardContent>
              </Card>
            )}
          </TabsContent>

          {/* PROFILE TAB - unchanged */}
          <TabsContent value="profile" className="space-y-6">
            {/* Profile Section */}
            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0">
                <CardTitle className="flex items-center gap-2">
                  <User className="h-5 w-5 text-primary" />
                  Health Profile
                </CardTitle>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setIsEditingProfile(!isEditingProfile)}
                  className="flex items-center gap-2"
                >
                  {isEditingProfile ? (
                    <>
                      <Save className="h-4 w-4" />
                      Save
                    </>
                  ) : (
                    <>
                      <Edit className="h-4 w-4" />
                      Edit
                    </>
                  )}
                </Button>
              </CardHeader>
              <CardContent>
                {isEditingProfile ? (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <Label>Name</Label>
                        <Input
                          value={editedProfile.name}
                          onChange={(e) =>
                            setEditedProfile({
                              ...editedProfile,
                              name: e.target.value,
                            })
                          }
                        />
                      </div>
                      <div>
                        <Label>Age</Label>
                        <Input
                          type="number"
                          value={editedProfile.age}
                          onChange={(e) =>
                            setEditedProfile({
                              ...editedProfile,
                              age: e.target.value,
                            })
                          }
                        />
                      </div>
                      <div>
                        <Label>Height (cm)</Label>
                        <Input
                          type="number"
                          value={editedProfile.height}
                          onChange={(e) =>
                            setEditedProfile({
                              ...editedProfile,
                              height: e.target.value,
                            })
                          }
                        />
                      </div>
                      <div>
                        <Label>Weight (kg)</Label>
                        <Input
                          type="number"
                          value={editedProfile.weight}
                          onChange={(e) =>
                            setEditedProfile({
                              ...editedProfile,
                              weight: e.target.value,
                            })
                          }
                        />
                      </div>
                    </div>
                    <Button onClick={handleProfileSave} className="w-full">
                      Save Changes
                    </Button>
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <p className="text-sm text-muted-foreground">Name</p>
                      <p className="font-semibold">{healthProfile.name}</p>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Age</p>
                      <p className="font-semibold">{healthProfile.age} years</p>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Height</p>
                      <p className="font-semibold">{healthProfile.height} cm</p>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Weight</p>
                      <p className="font-semibold">{healthProfile.weight} kg</p>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Gender</p>
                      <p className="font-semibold capitalize">
                        {healthProfile.gender}
                      </p>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Activity</p>
                      <p className="font-semibold capitalize">
                        {healthProfile.activityLevel}
                      </p>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Weight Tracking */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <History className="h-5 w-5 text-primary" />
                  Weight Tracking
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex gap-2">
                  <Input
                    type="number"
                    placeholder="Enter weight (kg)"
                    value={newWeight}
                    onChange={(e) => setNewWeight(e.target.value)}
                  />
                  <Button
                    onClick={addWeightEntry}
                    className="flex items-center gap-2"
                  >
                    <Plus className="h-4 w-4" />
                    Add
                  </Button>
                </div>
                <div className="space-y-2">
                  {weightHistory.map((entry, index) => (
                    <div
                      key={index}
                      className="flex justify-between items-center p-2 bg-muted rounded"
                    >
                      <span className="text-sm">{entry.date}</span>
                      <div className="text-right">
                        <p className="font-semibold">{entry.weight} kg</p>
                        <p className="text-xs text-muted-foreground">
                          BMI: {entry.bmi.toFixed(1)}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          {/* SETTINGS TAB - unchanged */}
          <TabsContent value="settings" className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Bell className="h-5 w-5 text-primary" />
                  Notifications
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center justify-between">
                  <Label>Meal Reminders</Label>
                  <Switch
                    checked={userSettings.notifications.mealReminders}
                    onCheckedChange={(value) =>
                      handleSettingChange(
                        "notifications",
                        "mealReminders",
                        value
                      )
                    }
                  />
                </div>
                <div className="flex items-center justify-between">
                  <Label>Progress Updates</Label>
                  <Switch
                    checked={userSettings.notifications.progressUpdates}
                    onCheckedChange={(value) =>
                      handleSettingChange(
                        "notifications",
                        "progressUpdates",
                        value
                      )
                    }
                  />
                </div>
                <div className="flex items-center justify-between">
                  <Label>Weekly Reports</Label>
                  <Switch
                    checked={userSettings.notifications.weeklyReports}
                    onCheckedChange={(value) =>
                      handleSettingChange(
                        "notifications",
                        "weeklyReports",
                        value
                      )
                    }
                  />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Shield className="h-5 w-5 text-primary" />
                  Privacy
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center justify-between">
                  <Label>Share Progress</Label>
                  <Switch
                    checked={userSettings.privacy.shareProgress}
                    onCheckedChange={(value) =>
                      handleSettingChange("privacy", "shareProgress", value)
                    }
                  />
                </div>
                <div className="flex items-center justify-between">
                  <Label>Public Profile</Label>
                  <Switch
                    checked={userSettings.privacy.publicProfile}
                    onCheckedChange={(value) =>
                      handleSettingChange("privacy", "publicProfile", value)
                    }
                  />
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
