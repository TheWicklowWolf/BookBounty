FROM python:3.14-slim

ARG RELEASE_VERSION
ENV RELEASE_VERSION=${RELEASE_VERSION} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DOCKERMODE=true \
    CONFIG_DIR=/bookbounty/config \
    LOG_ROOT=/bookbounty/config/log \
    TMP_DIR=/tmp/bookbounty \
    ENABLE_LOGGING=false \
    PYTHONPATH=/bookbounty/src/engine

RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu chromium xvfb libtk8.6 libtcl8.6 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /bookbounty

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && (pip uninstall -y python3-xlib || true) \
    && pip install --no-cache-dir --force-reinstall --no-deps python-xlib==0.33 \
    && python -c "import Xlib.X; assert hasattr(Xlib.X, 'FamilyServerInterpreted')"

COPY . .
RUN chmod +x thewicklowwolf-init.sh

EXPOSE 5000

ENTRYPOINT ["./thewicklowwolf-init.sh"]
