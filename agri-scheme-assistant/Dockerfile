FROM python:3.13-slim AS app

RUN useradd --create-home --uid 1000 appuser
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HF_HOME=/opt/hf

COPY requirements.txt .
# The CPU build of torch avoids several GB of GPU libraries
RUN TORCH="$(tr -d '\r' < requirements.txt | grep '^torch==')" \
    && pip install --no-cache-dir "$TORCH" --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# Include the embedding model, so starting the app needs no download
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')" \
    && chmod -R a+rX /opt/hf
ENV HF_HUB_OFFLINE=1

COPY backend.py frontend.py guardrails.py ./
COPY .streamlit .streamlit
RUN mkdir uploaded_schemes faiss_index && chown -R appuser:appuser /app
USER appuser

# Only for running the DeepEval suite. The live app uses the "app" stage.
FROM app AS eval
USER root
COPY requirements-eval.txt .
RUN pip install --no-cache-dir -r requirements-eval.txt
COPY evals evals
USER appuser
