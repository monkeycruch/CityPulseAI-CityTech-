FROM python:3.11-slim-bookworm

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements-demo-linux.lock ./
RUN python -m pip --isolated --disable-pip-version-check install --no-cache-dir --only-binary=:all: --require-hashes -r requirements-demo-linux.lock \
    && python -m pip check

COPY demo_api/__init__.py demo_api/catalog.py demo_api/routes.py demo_api/public.py demo_api/sample.py demo_api/sample.json ./demo_api/
COPY demo_ui/index.html demo_ui/dashboard.css demo_ui/dashboard.js demo_ui/map.js demo_ui/mark.svg ./demo_ui/

USER 10001:10001
EXPOSE 10000
CMD ["python", "-m", "demo_api.public"]
