FROM python:3.12.12-slim-bookworm

WORKDIR /srv/boletoai
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 boletoai
COPY app/ app/
COPY .streamlit/ .streamlit/

USER boletoai
ENV PYTHONPATH=/srv/boletoai \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
CMD ["python", "-m", "streamlit", "run", "app/dashboard.py", "--server.address=0.0.0.0", "--server.headless=true"]
