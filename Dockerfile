FROM apify/actor-python:3.12

WORKDIR /usr/src/app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md plugin.json ./
COPY src ./src
COPY skills ./skills
COPY .actor ./.actor

RUN pip install --no-cache-dir --no-deps -e .

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "uk_smb_risk_mcp.main"]
