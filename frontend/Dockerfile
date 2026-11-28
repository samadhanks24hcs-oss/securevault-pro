# Build context is the REPOSITORY ROOT (see docker-compose.yml). UNTESTED under Docker; the build commands and the
# transformed nginx config were verified separately (npm ci + build, `nginx -t`). See docs/deployment.md.
FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM nginx:1.27-alpine
ARG SERVER_NAME=localhost
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/security-headers.conf /etc/nginx/snippets/securevault-security-headers.conf
COPY --from=build /src/dist /usr/share/nginx/html
# Adapt the production config to this container: names, paths, and the API service address.
RUN sed -i \
      -e "s#server_name app.example.com;#server_name ${SERVER_NAME};#" \
      -e 's#/etc/letsencrypt/live/app.example.com/fullchain.pem#/certs/fullchain.pem#' \
      -e 's#/etc/letsencrypt/live/app.example.com/privkey.pem#/certs/privkey.pem#' \
      -e 's#root /var/www/securevault/dist;#root /usr/share/nginx/html;#' \
      -e 's#proxy_pass http://127.0.0.1:8000;#proxy_pass http://api:8000;#' \
      /etc/nginx/conf.d/default.conf
EXPOSE 80 443
