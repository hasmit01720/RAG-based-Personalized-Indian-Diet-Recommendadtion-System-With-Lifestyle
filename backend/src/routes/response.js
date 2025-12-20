import express from "express";
import { requireAuth } from "../middleware/auth.js";
import ResponseModel from "../models/Response.js";
import QueryModel from "../models/Query.js";

const router = express.Router();

/**
 * GET /api/v1/response/:id
 */
router.get("/:id", requireAuth, async (req, res) => {
  try {
    const { id } = req.params;
    const response = await ResponseModel.findById(id).populate({
      path: "query",
      select: "question user",
    });
    if (!response) return res.status(404).json({ error: "response_not_found" });

    // ensure user owns the query/response
    if (String(response.query.user) !== String(req.user._id)) {
      return res.status(403).json({ error: "forbidden" });
    }

    return res.json({ response });
  } catch (err) {
    console.error("Get response error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

/**
 * GET /api/v1/response/query/:queryId
 * list responses for a given query
 */
router.get("/query/:queryId", requireAuth, async (req, res) => {
  try {
    const { queryId } = req.params;
    const responses = await ResponseModel.find({ query: queryId });
    return res.json({ responses });
  } catch (err) {
    console.error("List responses error", err);
    return res
      .status(500)
      .json({ error: "internal_error", details: err.message });
  }
});

// simple API-key middleware (optional)
function requireApiKey(req, res, next) {
  const expected = process.env.BACKEND_API_KEY;
  if (!expected) return next();
  const auth = req.headers["authorization"] || "";
  if (auth === `Bearer ${expected}`) return next();
  return res.status(401).json({ error: "Unauthorized" });
}

router.post("/", requireApiKey, async (req, res) => {
  try {
    const payload = req.body; // parsed plan JSON from rag_pipeline
    // Example: store to DB using Response model, or return OK
    // const saved = await ResponseModel.create(payload);
    return res.json({
      status: "ok",
      received: true,
      received_keys: Object.keys(payload),
    });
  } catch (err) {
    console.error("response POST error", err);
    return res.status(500).json({ error: "server_error" });
  }
});

export default router;
