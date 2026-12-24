FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./

# Runs the job once and exits with code 0 if every upload succeeded.
ENTRYPOINT ["python"]
CMD ["main.py"]
