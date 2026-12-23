FROM node:22-alpine AS builder
WORKDIR /src
COPY package*.json ./
RUN npm ci --no-fund --no-audit
COPY . .
ARG REACT_APP_WHATSAPP_NUMBER
ARG REACT_APP_FIREBASE_API_KEY
ARG REACT_APP_FIREBASE_AUTH_DOMAIN
ARG REACT_APP_FIREBASE_PROJECT_ID
ARG REACT_APP_FIREBASE_APP_ID
ENV REACT_APP_API_URL=/api REACT_APP_DURABLE=yes
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=builder /src/build /srv
