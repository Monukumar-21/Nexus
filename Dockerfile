FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces runs containers as UID 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PORT=7860

WORKDIR $HOME/app

COPY --chown=user requirements.txt ./
RUN pip install --no-cache-dir --user -r requirements.txt pybind11 fastapi "uvicorn[standard]" numpy

COPY --chown=user CMakeLists.txt ./
COPY --chown=user cpp_engine/ ./cpp_engine/
COPY --chown=user backend/ ./backend/
COPY --chown=user frontend/ ./frontend/
COPY --chown=user ml_pipeline/ ./ml_pipeline/

# Compile C++17 mmap CSR + pybind11 module inside the container
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build -j \
    && rm -rf build

# Download compiled CSR + AS topology bundle at build time (set as a Space Variable or --build-arg)
ARG GRAPH_TAR_URL=""
RUN mkdir -p data/compiled_graph \
    && if [ -n "$GRAPH_TAR_URL" ]; then \
         curl -fL "$GRAPH_TAR_URL" | tar -xz -C data/compiled_graph; \
       fi

EXPOSE 7860

CMD ["sh", "-c", "uvicorn backend.app:app --host 0.0.0.0 --port ${PORT}"]