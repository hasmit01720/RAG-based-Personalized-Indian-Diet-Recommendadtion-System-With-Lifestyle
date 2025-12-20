import mongoose from "mongoose";
const { Schema, model } = mongoose;

const QuerySchema = new Schema({
  user: { type: Schema.Types.ObjectId, ref: "User", index: true },
  question: { type: String, required: true },
  sessionId: { type: String, default: "" },
  response: { type: Schema.Types.ObjectId, ref: "Response", default: null },
  metadata: { type: Schema.Types.Mixed, default: {} },
  status: { type: String, enum: ["processing","done","failed"], default: "processing" },
  createdAt: { type: Date, default: Date.now },
}, { strict: true });

export default model("Query", QuerySchema);
