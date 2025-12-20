import mongoose from "mongoose";

export async function connectMongo(mongoUri) {
  try {
    if (!mongoUri) {
      throw new Error("MONGO_URI not set in environment variables");
    }
    await mongoose.connect(mongoUri, {
      useNewUrlParser: true,
      useUnifiedTopology: true,
    });
    console.log("✅ Connected to MongoDB");
    return mongoose;
  } catch (err) {
    console.error("❌ MongoDB connection error:", err.message);
    throw err;
  }
}

export default { mongoose, connectMongo };
