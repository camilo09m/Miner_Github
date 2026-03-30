FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY visualizer/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY visualizer /app/visualizer

EXPOSE 8501

CMD ["streamlit", "run", "visualizer/app.py", "--server.address=0.0.0.0", "--server.port=8501"]
