FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY api/requirements.txt api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt
COPY api api
COPY config config
COPY db db
# data/ and results/ are mounted read-only by docker-compose (pipeline outputs)
RUN useradd -m app && mkdir -p /srv/api/uploads && chown -R app /srv/api/uploads
USER app
EXPOSE 8020
CMD ["uvicorn", "api.app.main:app", "--host", "0.0.0.0", "--port", "8020", "--proxy-headers"]
