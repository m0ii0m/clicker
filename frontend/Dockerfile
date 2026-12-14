FROM node:26.14.0-alpine3.25 AS build-stage
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
ARG VITE_SECRET_SALT
ENV VITE_SECRET_SALT=$VITE_SECRET_SALT
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31.7-alpine3.24
COPY --from=build-stage /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
