FROM nginxinc/nginx-unprivileged:1.29-alpine

USER root

RUN addgroup -S docker && \
    adduser -S -G docker -u 10001 docker && \
    chown -R docker:docker /etc/nginx /usr/share/nginx

COPY --chown=docker:docker nginx.conf /etc/nginx/nginx.conf
COPY --chown=docker:docker start.sh /start.sh

RUN chmod 755 /start.sh

USER docker

EXPOSE 8080

ENTRYPOINT ["/start.sh"]