FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY family_hub family_hub
RUN useradd --create-home hub && mkdir /data && chown hub /data
USER hub
ENV DATA_DIR=/data HUB_HOST=0.0.0.0 PYTHONUNBUFFERED=1
EXPOSE 8130
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8130/health', timeout=3)"
CMD ["python", "-m", "family_hub"]
