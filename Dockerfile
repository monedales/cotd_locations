FROM python:3.14

WORKDIR /app

RUN apt-get update && apt-get install -y libgl1 ffmpeg tesseract-ocr

ENV PYTHONUNBUFFERED=1

COPY --from=denoland/deno:bin-2.9.10 /deno /usr/local/bin/deno

COPY requirements.txt /app
RUN pip install -r requirements.txt
COPY . /app

WORKDIR /app/src

ENTRYPOINT ["python", "main.py"]