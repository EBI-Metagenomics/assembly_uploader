FROM mambaorg/micromamba:2-ubuntu22.04

LABEL org.opencontainers.image.source="https://github.com/EBI-Metagenomics/assembly_uploader" \
      org.opencontainers.image.description="MGnify assembly uploader (with ena-webin-cli), usable in Nextflow"

# Nextflow needs bash and `ps` (procps) inside the container to run tasks and collect
# trace/resource metrics; both are already in the micromamba Ubuntu base image.

COPY --chown=$MAMBA_USER:$MAMBA_USER requirements.yml /tmp/requirements.yml

RUN micromamba install -y -n base -f /tmp/requirements.yml && \
    micromamba clean --all --yes

ARG MAMBA_DOCKERFILE_ACTIVATE=1

COPY --chown=$MAMBA_USER:$MAMBA_USER . /app

# all runtime dependencies come from conda (requirements.yml); install only the package itself
RUN pip install --no-cache-dir --no-deps /app

# Nextflow (and Singularity/Apptainer) bypass the micromamba entrypoint that activates the env,
# so put the env on PATH explicitly for the tools to be found
ENV PATH="${MAMBA_ROOT_PREFIX}/bin:${PATH}"
