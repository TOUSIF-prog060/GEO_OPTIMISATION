# Model server image: the Champion and best Competitor of one training run.
# Build with:  python scripts/build_model_image.py   (stages the model files, then builds)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

# Exact versions the model was trained with: other scikit-learn versions may not load it.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py .
COPY model/ model/

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8080/health').status != 200)"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
