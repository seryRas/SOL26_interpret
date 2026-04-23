### podman

# 1. STAGE: check
FROM python:3.14-rc-slim AS check
RUN apt-get update && apt-get install -y curl \
    && curl -fsSL https://deb.nodesource.com/setup_24.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY int/requirements*.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/requirements-dev.txt

RUN npm install -g eslint@~9.32.0 typescript@~5.9.0 typescript-eslint@~8.52.0 @types/node@~24.10.0 prettier@~3.7.0

WORKDIR /src
RUN mkdir -p /src/int /src/tester

ENTRYPOINT ["bash"]

# 2. STAGE: build-test
FROM node:24-slim AS build-test
WORKDIR /src/tester
COPY tester/package*.json ./
RUN npm ci
COPY tester/ ./
RUN npm run build

# 3. STAGE: build
FROM python:3.14-rc-slim AS build
WORKDIR /src/int
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY int/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 4. STAGE: runtime
FROM python:3.14-rc-slim AS runtime
WORKDIR /app/int

COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY int/src ./src

ENTRYPOINT ["python3", "/app/int/src/solint.py"]
# 5. STAGE: test
FROM runtime AS test

RUN apt-get update && apt-get install -y curl \
    && curl -fsSL https://deb.nodesource.com/setup_24.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/tester

COPY --from=build-test /src/tester/package*.json ./
RUN npm ci --omit=dev
COPY --from=build-test /src/tester/dist ./dist

RUN pip install lark
COPY tester/sol_to_xml.py /usr/local/bin/sol2xml
RUN chmod +x /usr/local/bin/sol2xml

ENV INT_SCRIPT="/app/int/src/solint.py"
ENV PARSE_SCRIPT="/usr/local/bin/sol2xml"

ENTRYPOINT ["node", "dist/tester.js"]
