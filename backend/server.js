import express from "express";
import cors from "cors";
import dotenv from "dotenv";
import { connectMongo } from "./src/config/db.js";
import authRoutes from "./src/routes/auth.js";
import profileRoutes from "./src/routes/profile.js";
import queryRoutes from "./src/routes/query.js";
import responseRoutes from "./src/routes/response.js";
import userRoutes from "./src/routes/user.js";

dotenv.config();
const app = express();

// ✅ Add CORS middleware BEFORE routes
app.use(
  cors({
    origin: [
      "http://localhost:3000",
      "http://localhost:3001",
      "http://127.0.0.1:3000",
      "http://127.0.0.1:3001",
    ],
    credentials: true,
    methods: ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allowedHeaders: ["Content-Type", "Authorization"],
  })
);

// Parse JSON
app.use(express.json());

// Connect to MongoDB
const mongoUri = process.env.MONGO_URI;
connectMongo(mongoUri).catch((err) => {
  console.error("Failed to connect to MongoDB:", err);
  process.exit(1);
});

// Routes
app.use("/api/v1/auth", authRoutes);
app.use("/api/v1/profile", profileRoutes);
app.use("/api/v1/query", queryRoutes);
app.use("/api/v1/response", responseRoutes);
app.use("/api/v1/user", userRoutes);

// Health check
app.get("/health", (req, res) => {
  res.json({ status: "ok" });
});

const PORT = process.env.PORT || 3000;
app.listen(PORT, () => {
  console.log(`Server listening on port ${PORT}`);
});
