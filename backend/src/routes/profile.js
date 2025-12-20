import express from "express";
import { requireAuth } from "../middleware/auth.js";
import Profile from "../models/Profile.js";
import User from "../models/User.js";

const router = express.Router();

/**
 * POST /api/v1/profile
 * create or update profile for authenticated user
 * or allow upsert by userEmail for non-auth usage (optional)
 */
router.post("/", requireAuth, async (req, res) => {
  try {
    const user = req.user;
    const {
      name,
      age,
      height_cm,
      weight_kg,
      gender,
      diet_preference,
      activity_level,
      health_goal,
      medical_conditions,
      food_preferences,
      vitamin_deficiencies,
      notes,
    } = req.body;

    if (!name) return res.status(400).json({ error: "name required" });

    const profileData = {
      user: user._id,
      name,
      age,
      height_cm,
      weight_kg,
      gender,
      diet_preference,
      activity_level,
      health_goal,
      medical_conditions: medical_conditions || [],
      food_preferences: food_preferences || [],
      vitamin_deficiencies: vitamin_deficiencies || [],
      notes,
    };

    const profile = await Profile.findOneAndUpdate(
      { user: user._id },
      { $set: profileData },
      { upsert: true, new: true, setDefaultsOnInsert: true }
    );

    // optionally update user's name
    if (!user.name && name) {
      await User.findByIdAndUpdate(user._id, { name });
    }

    return res.json({ ok: true, profile });
  } catch (err) {
    console.error("Profile upsert error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

/**
 * GET /api/v1/profile/me
 */
router.get("/me", requireAuth, async (req, res) => {
  try {
    const profile = await Profile.findOne({ user: req.user._id });
    if (!profile) return res.status(404).json({ error: "profile_not_found" });
    return res.json({ profile });
  } catch (err) {
    console.error("Profile get error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

export default router;
