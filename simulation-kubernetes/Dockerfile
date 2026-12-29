# Trois images à partir du même fichier : flower (serveur et sites), controleur, tableau
FROM python:3.13-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_RETRIES=15 PIP_DEFAULT_TIMEOUT=60 TZ=Africa/Casablanca \
    FLWR_TELEMETRY_ENABLED=0 FLWR_SUPEREXEC_TASK_POLL_INTERVAL=0.1
WORKDIR /app
RUN useradd --create-home airan && mkdir /donnees && chown airan /donnees /app

FROM base AS flower
# Version de PyTorch sans carte graphique, beaucoup plus légère
RUN pip install torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
RUN pip install flwr==1.47.0 numpy==2.5.5 requests==2.34.2
COPY application application
COPY programme_site.py comparer.py tester.py ./
USER airan

FROM base AS controleur
RUN pip install flwr==1.47.0 fastapi==0.138.2 uvicorn==0.49.0 httpx==0.29.0
RUN mkdir -p /root/.flwr && printf '[superlink]\ndefault = "local"\n\n[superlink.local]\naddress = "superlink:9091"\ninsecure = true\n' > /root/.flwr/config.toml
COPY application application
COPY api.py services.py services_kubernetes.py ./
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8300", "--log-level", "warning"]

FROM base AS tableau
RUN pip install streamlit==1.69.0 altair==6.4.0 numpy==2.5.5 pandas==3.1.2 requests==2.34.2
COPY .streamlit .streamlit
COPY tableau.py carte.html ./
USER airan
CMD ["streamlit", "run", "tableau.py", "--server.port", "8301", "--server.address", "0.0.0.0", "--server.headless", "true", "--browser.gatherUsageStats", "false"]
