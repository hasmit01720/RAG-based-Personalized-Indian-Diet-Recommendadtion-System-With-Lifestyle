import express from "express";
import { requireAuth } from "../middleware/auth.js";
import User from "../models/User.js";
import Profile from "../models/Profile.js";

const router = express.Router();

/**
 * GET /api/v1/user/me
 */
router.get("/me", requireAuth, async (req, res) => {
  try {
    const user = await User.findById(req.user._id).select("-password");
    const profile = await Profile.findOne({ user: req.user._id });
    return res.json({ user, profile });
  } catch (err) {
    console.error("User me error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

/**
 * GET /api/v1/user/list
 * (admin-style; basic demo - in prod add role checks)
 */
router.get("/list", requireAuth, async (req, res) => {
  try {
    const users = await User.find().select("-password");
    return res.json({ users });
  } catch (err) {
    console.error("User list error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

export default router;
