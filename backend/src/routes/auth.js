import express from "express";
import User from "../models/User.js";
import { generateToken } from "../middleware/auth.js";

const router = express.Router();

/**
 * POST /api/v1/auth/signup
 * body: { email, password, name }
 */
router.post("/signup", async (req, res) => {
  try {
    const { email, password, name } = req.body;
    if (!email || !password)
      return res.status(400).json({ error: "email and password required" });

    const existing = await User.findOne({ email });
    if (existing) return res.status(409).json({ error: "email_exists" });

    const user = new User({ email, password, name });
    await user.save();

    const token = generateToken(user);
    return res.status(201).json({
      token,
      user: { id: user._id, email: user.email, name: user.name },
    });
  } catch (err) {
    console.error("Signup error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

/**
 * POST /api/v1/auth/login
 * body: { email, password }
 */
router.post("/login", async (req, res) => {
  try {
    const { email, password } = req.body;
    if (!email || !password)
      return res.status(400).json({ error: "email and password required" });

    const user = await User.findOne({ email });
    if (!user) return res.status(401).json({ error: "invalid_credentials" });

    const ok = await user.comparePassword(password);
    if (!ok) return res.status(401).json({ error: "invalid_credentials" });

    const token = generateToken(user);
    return res.json({
      token,
      user: { id: user._id, email: user.email, name: user.name },
    });
  } catch (err) {
    console.error("Login error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

export default router;
