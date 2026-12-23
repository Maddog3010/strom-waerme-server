FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/strom-waerme SW_ERST=/opt/strom-waerme SW_DATEN=/daten SW_PORT=8099 SW_LAEUFT_AUF=docker
RUN useradd --system --uid 10099 --home-dir /daten stromwaerme && install -d -m 0700 -o stromwaerme -g stromwaerme /daten
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements.txt && rm /tmp/requirements.txt
# Hinein kommt genau der Inhalt des Update-Pakets
ADD dist/strom-waerme.tar.gz /opt/strom-waerme/
WORKDIR /opt/strom-waerme
USER stromwaerme
VOLUME /daten
EXPOSE 8099
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=60s --timeout=5s --start-period=120s CMD ["python", "-c", "import os,urllib.request as u;u.urlopen('http://127.0.0.1:'+os.environ['SW_PORT']+'/api/gesund',timeout=4)"]
CMD ["python", "-m", "starter"]
