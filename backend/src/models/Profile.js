import mongoose from "mongoose";
const { Schema, model } = mongoose;

const ProfileSchema = new Schema({
  user: { type: Schema.Types.ObjectId, ref: "User", required: true, index: true },

  name: { type: String, default: "" },
  age: { type: Number, default: 30 },
  height_cm: { type: Number, default: 170 },
  weight_kg: { type: Number, default: 70 },
  gender: { type: String, default: "male" },
  diet_preference: { type: String, default: "veg" },
  activity_level: { type: String, default: "moderate" },
  health_goal: { type: String, default: "maintain" },
  medical_conditions: { type: String, default: "none" },
  food_preferences: { type: String, default: "" },
  vitamin_deficiencies: { type: String, default: "none" },
  notes: { type: String, default: "" },
}, { strict: true });

ProfileSchema.pre("save", function (next) {
  this.updatedAt = Date.now();
  next();
});

export default model("Profile", ProfileSchema);
