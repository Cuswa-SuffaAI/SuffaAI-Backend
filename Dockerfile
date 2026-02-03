FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

# Install Python 3.11 and pip
RUN apt-get update && apt-get install -y \
    software-properties-common \
    && add-apt-repository ppa:deadsnakes/ppa \
    && apt-get update && apt-get install -y \
    python3.11 \
    python3.11-distutils \
    python3.11-venv \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3.11 /usr/bin/python \
    && curl -sS https://bootstrap.pypa.io/get-pip.py | python3.11

WORKDIR /backend

COPY requirements.txt /backend/requirements.txt

# Install PyTorch with CUDA support first, then other requirements
RUN pip install --no-cache-dir --ignore-installed torch --index-url https://download.pytorch.org/whl/cu124 \
    && pip install --no-cache-dir --ignore-installed -r requirements.txt

COPY . /backend/

EXPOSE 5001

CMD ["python", "app.py"]
