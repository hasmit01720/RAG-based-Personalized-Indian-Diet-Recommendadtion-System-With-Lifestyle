import json
import os
import logging
import warnings
from typing import List

import pandas as pd

# Unstructured for PDF parsing
from unstructured.partition.pdf import partition_pdf
from unstructured.chunking.title import chunk_by_title

# LangChain Document class
from langchain_core.documents import Document

# Transformers for summarization
from transformers import pipeline

# ==========================
#   GLOBAL CONFIG
# ==========================

#  Suppress pdfminer spam logs
logging.getLogger("pdfminer").setLevel(logging.CRITICAL)
warnings.filterwarnings("ignore", message=".*invalid float value.*")

CHECKPOINT_FILE = "checkpoint.json"
CHUNKS_FILE = "chunks_export.json"

# Initialize summarizer globally (faster than reloading inside function)
summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")


# ==========================
#   CHECKPOINT HELPERS
# ==========================

def load_checkpoint() -> set:
    """Load processed PDF filenames from checkpoint."""
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_checkpoint(processed_files: set):
    """Save processed PDF filenames to checkpoint."""
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump(list(processed_files), f)


# ==========================
#   PDF PROCESSING
# ==========================

def partition_document(file_path: str):
    """Extract elements from PDF using Unstructured."""
    print(f" Partitioning document: {file_path}")
    try:
        elements = partition_pdf(
            filename=file_path,
            strategy="hi_res",
            infer_table_structure=True,
            extract_image_block_types=["Image"],
            extract_image_block_to_payload=True
        )
    except Exception as e:
        print(f" Hi-res parsing failed ({e}), falling back to fast mode...")
        elements = partition_pdf(
            filename=file_path,
            strategy="fast",
            infer_table_structure=False
        )

    print(f" Extracted {len(elements)} elements")
    return elements


def create_chunks_by_title(elements):
    """Create intelligent chunks using title-based strategy."""
    print("🔨 Creating smart chunks...")
    chunks = chunk_by_title(
        elements,
        max_characters=1500,
        new_after_n_chars=1000,
        combine_text_under_n_chars=500
    )
    print(f" Created {len(chunks)} chunks")
    return chunks


def separate_content_types(chunk):
    """Analyze content types in a chunk: text, tables, images."""
    content_data = {
        'text': chunk.text,
        'tables': [],
        'images': [],
        'types': ['text']
    }

    if hasattr(chunk, 'metadata') and hasattr(chunk.metadata, 'orig_elements'):
        for element in chunk.metadata.orig_elements:
            element_type = type(element).__name__

            if element_type == 'Table':
                content_data['types'].append('table')
                table_html = getattr(element.metadata, 'text_as_html', element.text)
                content_data['tables'].append(table_html)

            elif element_type == 'Image':
                if hasattr(element, 'metadata') and hasattr(element.metadata, 'image_base64'):
                    content_data['types'].append('image')
                    content_data['images'].append(element.metadata.image_base64)

    content_data['types'] = list(set(content_data['types']))
    return content_data


def create_ai_enhanced_summary(text: str, tables: List[str], images: List[str]) -> str:
    """Create AI-enhanced summary for mixed content using a local model."""
    try:
        prompt_text = f"TEXT CONTENT: {text}\n"

        if tables:
            prompt_text += "TABLES:\n"
            for i, table in enumerate(tables):
                prompt_text += f"Table {i+1}:\n{table}\n\n"

        if images:
            prompt_text += f"[Contains {len(images)} images - visual content present]\n"

        summary = summarizer(prompt_text, max_length=300, min_length=100, do_sample=False)[0]['summary_text']
        return summary

    except Exception as e:
        print(f"     ❌ Summary failed: {e}")
        summary = f"{text[:300]}..."
        if tables:
            summary += f" [Contains {len(tables)} table(s)]"
        if images:
            summary += f" [Contains {len(images)} image(s)]"
        return summary


def summarise_chunks(chunks):
    """Process all chunks with AI summaries."""
    print(" Processing chunks with AI Summaries...")

    langchain_documents = []
    total_chunks = len(chunks)

    for i, chunk in enumerate(chunks):
        current_chunk = i + 1
        print(f"   Processing chunk {current_chunk}/{total_chunks}")

        content_data = separate_content_types(chunk)

        print(f"     Types found: {content_data['types']}")
        print(f"     Tables: {len(content_data['tables'])}, Images: {len(content_data['images'])}")

        if content_data['tables'] or content_data['images'] or len(content_data['text']) > 2000:
            print(f"     → Creating summary for content...")
            enhanced_content = create_ai_enhanced_summary(
                content_data['text'],
                content_data['tables'],
                content_data['images']
            )
            print(f"     → Summary created successfully")
            print(f"     → Enhanced content preview: {enhanced_content[:200]}...")
        else:
            print(f"     → Using raw text (simple content)")
            enhanced_content = content_data['text']

        doc = Document(
            page_content=enhanced_content,
            metadata={
                "original_content": json.dumps({
                    "raw_text": content_data['text'],
                    "tables_html": content_data['tables'],
                    "images_base64": content_data['images']
                })
            }
        )

        langchain_documents.append(doc)

    print(f" Processed {len(langchain_documents)} chunks")
    return langchain_documents


def process_single_pdf(pdf_path: str):
    elements = partition_document(pdf_path)
    chunks = create_chunks_by_title(elements)
    processed_chunks = summarise_chunks(chunks)
    return processed_chunks


def export_chunks_to_json(new_chunks, filename=CHUNKS_FILE):
    """Append new chunks to the JSON file (incremental save)."""
    existing_data = []
    if os.path.exists(filename):
        with open(filename, "r", encoding="utf-8") as f:
            try:
                existing_data = json.load(f)
            except json.JSONDecodeError:
                existing_data = []

    start_id = len(existing_data) + 1
    export_data = []

    for i, doc in enumerate(new_chunks):
        chunk_data = {
            "chunk_id": start_id + i,
            "enhanced_content": doc.page_content,
            "metadata": {
                "original_content": json.loads(doc.metadata.get("original_content", "{}"))
            }
        }
        export_data.append(chunk_data)

    existing_data.extend(export_data)

    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(existing_data, f, indent=2, ensure_ascii=False)

    print(f" Exported {len(export_data)} new chunks to {filename}")
    return export_data


def process_all_pdfs(pdf_dir: str = "data/pdfs"):
    all_pdf_docs = []
    processed_files = load_checkpoint()

    if os.path.exists(pdf_dir) and os.path.isdir(pdf_dir):
        pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]

        for pdf in pdf_files:
            if pdf in processed_files:
                print(f" Skipping already processed file: {pdf}")
                continue

            pdf_path = os.path.join(pdf_dir, pdf)
            print(f"Processing PDF: {pdf}")

            try:
                docs = process_single_pdf(pdf_path)
                all_pdf_docs.extend(docs)

                #  Save checkpoint after each successful file
                processed_files.add(pdf)
                save_checkpoint(processed_files)

                #  Save chunks incrementally
                export_chunks_to_json(docs)

            except Exception as e:
                print(f"❌ Failed to process {pdf}: {e}")

    return all_pdf_docs


# ==========================
#   CSV PROCESSING
# ==========================

def load_single_csv(csv_path: str):
    df = pd.read_csv(csv_path)
    docs = []

    for _, row in df.iterrows():
        content = row.to_json()
        doc = Document(
            page_content=content,
            metadata={"source": csv_path, "original_content": json.dumps({"type": "csv_row"})}
        )
        docs.append(doc)

    return docs


def load_all_csvs(csv_dir: str = "data/csvs"):
    all_csv_docs = []

    if os.path.exists(csv_dir) and os.path.isdir(csv_dir):
        csv_files = [f for f in os.listdir(csv_dir) if f.lower().endswith('.csv')]

        for csv in csv_files:
            csv_path = os.path.join(csv_dir, csv)
            print(f"Processing CSV: {csv}")
            docs = load_single_csv(csv_path)
            all_csv_docs.extend(docs)

            #  Save CSV docs incrementally
            export_chunks_to_json(docs)

    return all_csv_docs


# ==========================
#   MAIN LOADER
# ==========================

def load_all_data(pdf_dir: str = "data/pdfs", csv_dir: str = "data/csvs"):
    all_docs = []
    pdf_docs = process_all_pdfs(pdf_dir)
    all_docs.extend(pdf_docs)
    csv_docs = load_all_csvs(csv_dir)
    all_docs.extend(csv_docs)
    return all_docs


# ==========================
#   RUN SCRIPT
# ==========================

if __name__ == "__main__":
    all_documents = load_all_data()
    print(f" Completed processing. Total documents: {len(all_documents)}")
