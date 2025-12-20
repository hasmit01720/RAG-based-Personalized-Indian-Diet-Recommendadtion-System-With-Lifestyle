# embeddings.py
# This module generates vector embeddings for chunks (LangChain Documents) from data_loader.py.
# Handles multimodal content: text (SentenceTransformer) + images (CLIP), combined into hybrid vectors.
# Embeddings are 896-dimensional (384 text + 512 image) for unified RAG retrieval.
# Integrates with hybrid search concepts from notebooks.

import json
import numpy as np
from typing import List, Tuple
from langchain_core.documents import Document

# Text embeddings
from sentence_transformers import SentenceTransformer

# Image embeddings
from transformers import CLIPProcessor, CLIPModel
import torch
import base64
from io import BytesIO
from PIL import Image

# Global model initialization (loaded once for efficiency)
text_embedder = SentenceTransformer('all-MiniLM-L6-v2')  # 384-dim text embeddings
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

def embed_text(text: str) -> np.ndarray:
    """
    Generate a dense vector embedding for the input text.
    
    Args:
        text (str): The text content to embed (e.g., document.page_content).
    
    Returns:
        np.ndarray: 384-dimensional embedding vector.
    """
    return text_embedder.encode(text, convert_to_numpy=True, show_progress_bar=False)

def embed_image(base64_str: str) -> np.ndarray:
    """
    Generate a dense vector embedding for a base64-encoded image.
    
    Args:
        base64_str (str): Base64-encoded image data from metadata.
    
    Returns:
        np.ndarray: 512-dimensional embedding vector, or zeros on failure.
    """
    try:
        # Decode and load image
        img_data = base64.b64decode(base64_str)
        img = Image.open(BytesIO(img_data)).convert('RGB')  # Standardize to RGB
        
        # Generate embedding
        inputs = clip_processor(images=img, return_tensors="pt")
        with torch.no_grad():
            img_emb = clip_model.get_image_features(**inputs).numpy().flatten()
        return img_emb
    except Exception as e:
        print(f"Warning: Image embedding failed ({e}); using zero vector.")
        return np.zeros(512)

def combine_embeddings(text_emb: np.ndarray, img_embs: List[np.ndarray]) -> np.ndarray:
    """
    Fuse text and image embeddings into a single hybrid vector.
    
    Args:
        text_emb (np.ndarray): 384-dim text embedding.
        img_embs (List[np.ndarray]): List of 512-dim image embeddings.
    
    Returns:
        np.ndarray: 896-dim combined vector (concatenated text + averaged images).
    """
    if not img_embs:
        # No images: pad text embedding with zeros
        return np.pad(text_emb, (0, 512), 'constant')
    
    # Average multiple image embeddings
    avg_img_emb = np.mean(img_embs, axis=0)
    
    # Concatenate text and averaged image
    return np.concatenate([text_emb, avg_img_emb])

def embed_documents(docs: List[Document]) -> List[Tuple[np.ndarray, Document]]:
    """
    Convert a list of LangChain Documents (chunks) to embedded vectors.
    Processes text from page_content and images from metadata.original_content.
    
    Args:
        docs (List[Document]): Chunks from data_loader.py (e.g., from load_all_data()).
    
    Returns:
        List[Tuple[np.ndarray, Document]]: List of (embedding, document) pairs for vector store indexing.
    """
    if not docs:
        print("No documents provided for embedding.")
        return []
    
    embedded_docs = []
    for i, doc in enumerate(docs):
        print(f"Embedding document {i+1}/{len(docs)}...")
        
        # Embed text content
        text_emb = embed_text(doc.page_content)
        
        # Extract and embed images from metadata (if present)
        img_embs = []
        if "original_content" in doc.metadata:
            try:
                original = json.loads(doc.metadata["original_content"])
                images_base64 = original.get("images_base64", [])
                for img_b64 in images_base64:
                    img_emb = embed_image(img_b64)
                    if np.any(img_emb):  # Skip invalid zero vectors
                        img_embs.append(img_emb)
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                print(f"Warning: Failed to parse metadata for document {i+1}: {e}")
        
        # Combine into hybrid embedding
        combined_emb = combine_embeddings(text_emb, img_embs)
        
        embedded_docs.append((combined_emb, doc))
    
    embedding_dim = combined_emb.shape[0]
    print(f" Generated {len(embedded_docs)} embeddings (dimension: {embedding_dim}).")
    return embedded_docs

if __name__ == "__main__":
    from data_loader import load_all_data  # Assuming integration
    docs = load_all_data()
    embedded = embed_documents(docs)
    # Proceed to vector store (e.g., FAISS)