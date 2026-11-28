# WerbSMSI.AI – Développé par @WerbHat
# Passerelle WerbSMSI.AI (harness). Construite EN ZONE CONNECTÉE, exportée par `docker save`
# dans le kit USB (outils/preparer_kit.py logiciels), jamais construite sur le système isolé.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    WERBSMSI_AI_CONFIG=/app/config/werbsmsi_ai.json

RUN groupadd --system werb && useradd --system --gid werb --home-dir /app --shell /usr/sbin/nologin werb
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y pytest pygments iniconfig pluggy

COPY sources/ sources/
COPY outils/ outils/
COPY skills/ skills/
COPY evaluation/ evaluation/

# Configuration, corpus externe, données (index, journaux) et espace : montés en volumes
RUN mkdir -p /app/config /app/donnees /app/corpus /app/sas && chown -R werb:werb /app/donnees /app/sas
USER werb
EXPOSE 8443
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,ssl;urllib.request.urlopen('https://127.0.0.1:8443/sante',context=ssl._create_unverified_context(),timeout=4)" || exit 1
CMD ["python", "outils/passerelle.py"]
