FROM node:22-bookworm-slim
ENV NODE_ENV=production ASSISTANT_HOST=0.0.0.0 ASSISTANT_PORT=8010
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-nanum && rm -rf /var/lib/apt/lists/*
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts
COPY *.mjs dashboard-report.css ./
USER node
EXPOSE 8010
CMD ["node", "index.mjs"]
