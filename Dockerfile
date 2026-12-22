FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY app.py ./
COPY sql/ ./sql/
USER 10001:10001
EXPOSE 8765
CMD ["python", "app.py", "--no-browser", "--container"]
