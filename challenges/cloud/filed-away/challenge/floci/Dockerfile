FROM floci/floci:2.5.0-compat

COPY init/ready.d/10-seed.py /etc/floci/init/ready.d/10-seed.py

RUN chmod 0755 /etc/floci/init/ready.d/10-seed.py

USER 1001:0

ENTRYPOINT ["/app/application"]
CMD ["-Dquarkus.http.host=0.0.0.0"]
