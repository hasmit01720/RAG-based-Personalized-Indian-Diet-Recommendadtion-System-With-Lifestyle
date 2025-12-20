import mongoose from "mongoose";

const { Schema, model } = mongoose;

const ResponseSchema = new Schema(
  {
    user: { type: Schema.Types.ObjectId, ref: "User", index: true },
    query: { type: Schema.Types.ObjectId, ref: "Query", index: true },
    answer: { type: String, default: "" },
    parsed_plan: { type: Schema.Types.Mixed, default: {} },
    provenance: { type: [Schema.Types.Mixed], default: [] },
    vectorIds: { type: [Schema.Types.Mixed], default: [] },
    sources: { type: [String], default: [] },
    chunks_used: { type: Number, default: 0 },
    model: { type: String, default: "" },
    latencyMs: { type: Number, default: 0 },
    full_payload: { type: Schema.Types.Mixed, default: {} },
    createdAt: { type: Date, default: Date.now },
  },
  { strict: true }
);

export default model("Response", ResponseSchema);
