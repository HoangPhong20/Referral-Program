FROM python:3.11-slim

WORKDIR /app

# Cài dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy code
COPY . .

# Tạo thư mục output (tránh lỗi khi mount)
RUN mkdir -p /app/output /app/docs

CMD ["python", "your_script.py"]