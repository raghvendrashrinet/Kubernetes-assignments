FROM mcr.microsoft.com/azure-cli:latest

RUN tdnf install -y postgresql && tdnf clean all

WORKDIR /app
COPY backup.sh /app/backup.sh
RUN sed -i 's/\r$//' /app/backup.sh && chmod 0555 /app/backup.sh

ENTRYPOINT ["/app/backup.sh"]
