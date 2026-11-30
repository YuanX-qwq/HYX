FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    texlive-latex-base texlive-latex-recommended texlive-latex-extra \
    texlive-fonts-recommended texlive-bibtex-extra biber && rm -rf /var/lib/apt/lists/*
WORKDIR /skill
COPY . /skill
ENTRYPOINT ["python3", "scripts/latexkit.py"]
