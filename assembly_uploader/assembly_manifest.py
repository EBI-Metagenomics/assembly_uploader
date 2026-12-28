#!/usr/bin/env python
# -*- coding: utf-8 -*-

# Copyright 2024 EMBL - European Bioinformatics Institute
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import csv
import hashlib
import importlib.metadata
import json
import logging
import os
from datetime import datetime
from pathlib import Path

import click

from .constants import CLONE_OR_ISOLATE, METAGENOME, METATRANSCRIPTOME
from .ena_queries import EnaQuery

logging.basicConfig(level=logging.INFO)

__version__ = importlib.metadata.version("assembly_uploader")


def parse_info(data_file, data_file_delimiter):
    with open(data_file, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=data_file_delimiter))


def get_md5(path_to_file):
    md5_hash = hashlib.md5()
    with open(path_to_file, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            md5_hash.update(chunk)
    return md5_hash.hexdigest()


def create_assembly_alias(assembly_md5, runs, sample, test=False):
    """
    Creates an alias for an assembly based on the MD5 of the FASTA file, runs,
    and an optional test flag.

    The alias consists of:
    1. The first run accession prefixed with '_others' if multiple runs exist (co-assembly) or sample accession when no runs were provided.
    2. The first 12 characters of the MD5 hash of the assembly file for uniqueness.
    3. If `test` is True, a timestamp-based MD5 hash (first 8 characters) is added
        to make test submissions of the same day unique.
    4. Raises a ValueError if the alias exceeds 50 characters to comply with ENA standards.

    :param assembly_md5: The MD5 hash of the assembly FASTA file.
    :param runs: A list of run accessions (may be empty string for sample-only submissions).
    :param test: Flag indicating if the alias is for testing. Default is False.
    :param sample: Sample accession, used as prefix when `runs` argument is empty.
    :return: The constructed assembly alias.
    :raises ValueError: If runs and sample are both absent, or if the alias exceeds 50 characters.
    """
    if runs:
        prefix = f"{runs[0]}{'_others' if len(runs) > 1 else ''}"
    elif sample:
        prefix = sample
    else:
        raise ValueError("Either runs or sample must be provided for assembly alias.")
    assembly_alias = f"{prefix}_{assembly_md5[:12]}"

    if test:
        hash_part = hashlib.md5(datetime.now().isoformat().encode()).hexdigest()[:8]
        assembly_alias += f"_{hash_part}"

    if len(assembly_alias) > 50:
        raise ValueError(
            f"Assembly alias {assembly_alias} is too long. ENA allows maximum 50 characters."
        )

    return assembly_alias


class AssemblyManifestGenerator:
    def __init__(
        self,
        study: str,  # only used to name the upload directory
        assembly_study: str,
        assemblies_table: Path,
        assemblies_table_delimiter: str,
        output_dir: Path = None,
        force: bool = False,
        private: bool = False,
        tpa: bool = False,
        test: bool = False,
        text_manifest: bool = False,
    ):
        """
        Create an assembly manifest file for uploading assemblies detailed in assemblies_table into the assembly_study.
        :param study: study accession of the raw reads study
        :param assembly_study: study accession of the assembly study (e.g. created by Study XMLs)
        :param assemblies_table: path to assemblies file, listing runs, coverage, assembler, version, filepath of each assembly
                            Optionally, a 'Sample' column can be included to specify sample accession for co-assemblies
                            Optionally, a 'Library' column can be included (metagenome or metatranscriptome);
                            defaults to metagenome when not specified
                            The 'Coverage' column is optional for metatranscriptome rows
                            Optionally, 'MinGapLength', 'MoleculeType' and 'Description' columns can be included;
                            they are written to the manifest only when non-empty
        :param assemblies_table_delimiter: assembly table delimiter (default: comma)
        :param output_dir: path to output directory, otherwise CWD
        :param force: overwrite existing manifests
        :param private: is this a private study?
        :param tpa: is this a third-party assembly?
        :param test: add a timestamp to assembly aliases (for ENA TEST server submissions)
        :param text_manifest: write legacy tab-separated text manifests (.manifest)
                              instead of the default JSON manifests (.manifest.json)

        """
        self.study = study
        self.metadata = parse_info(assemblies_table, assemblies_table_delimiter)
        self.new_project = assembly_study

        self.upload_dir = (output_dir or Path(".")) / Path(f"{self.study}_upload")
        self.upload_dir.mkdir(exist_ok=True, parents=True)

        self.force = force
        self.private = private
        self.tpa = tpa
        self.test = test
        self.text_manifest = text_manifest

    def generate_manifest(
        self,
        runs: list,
        sample: str,
        sequencer: list,
        coverage: str | None,
        assembler: str,
        assembler_version: str,
        assembly_path: Path,
        library: str = METAGENOME,
        min_gap_length: str | None = None,
        molecule_type: str | None = None,
        description: str | None = None,
    ) -> Path | None:
        """
        Generate a manifest file for submission to ENA.

        This method writes a manifest file for an assembly built from one or more sequencing runs.

        :param runs: Comma-separated list of ENA runs' accessions used in the assembly.
        :param sample: Sample accession. Can only be one sample accession, even for co-assemblies.
        :param sequencer: List of instrument model(s) used for sequencing.
        :param coverage: Reported coverage of the assembly. Required for metagenomes and clone or isolate assemblies;
                         optional (and not written to the manifest) for metatranscriptomes.
        :param assembler: Name of the assembler used.
        :param assembler_version: Version of the assembler.
        :param assembly_path: Path to the assembly FASTA file (gzipped).
        :param library: metagenome, metatranscriptome, or clone or isolate. Defaults to metagenome.
        :param min_gap_length: optional MINGAPLENGTH (minimum number of Ns treated as a gap).
        :param molecule_type: optional MOLECULETYPE (e.g. 'genomic DNA', 'genomic RNA', 'viral cRNA').
        :param description: optional free-text DESCRIPTION of the assembly.

        """
        runs_str = ",".join(runs)
        sequencer_str = ",".join(sequencer)
        message_str = f"run(s) {runs_str}" if runs else f"sample {sample}"

        logging.info(f"Writing manifest for {message_str}")
        #   sanity check assembly file provided
        if not assembly_path.exists():
            logging.error(
                f"Assembly path {assembly_path} does not exist. Skipping manifest for {message_str}"
            )
            return None
        if library != METATRANSCRIPTOME and not coverage:
            logging.error(
                f"Coverage is required for metagenome and clone or isolate assemblies. Skipping manifest for {message_str}"
            )
            return None
        valid_extensions = (".fa.gz", ".fna.gz", ".fasta.gz")
        if not str(assembly_path).endswith(valid_extensions):
            logging.error(
                f"Assembly file {assembly_path} is either not fasta format or not compressed for "
                f"{message_str}."
            )
            return None
        assembly_md5 = get_md5(assembly_path)
        assembly_alias = create_assembly_alias(assembly_md5, runs, sample, self.test)
        assembler = f"{assembler} v{assembler_version}"
        assembly_type = (
            METATRANSCRIPTOME
            if library == METATRANSCRIPTOME
            else (
                CLONE_OR_ISOLATE
                if library == CLONE_OR_ISOLATE
                else f"primary {METAGENOME}"
            )
        )
        manifest_suffix = ".manifest" if self.text_manifest else ".manifest.json"
        manifest_path = Path(self.upload_dir) / f"{assembly_md5[:12]}{manifest_suffix}"
        #   skip existing manifests
        if os.path.exists(manifest_path) and not self.force:
            logging.warning(
                f"Manifest for {message_str} already exists at {manifest_path}. Skipping"
            )
            return manifest_path
        values = [
            ("STUDY", self.new_project),
            ("SAMPLE", sample),
            ("ASSEMBLYNAME", assembly_alias),
            ("ASSEMBLY_TYPE", assembly_type),
            ("PROGRAM", assembler),
            ("PLATFORM", sequencer_str),
            ("FASTA", assembly_path),
        ]
        # COVERAGE is only applicable to metagenome and clone or isolate assemblies
        if library != METATRANSCRIPTOME:
            values.insert(4, ("COVERAGE", coverage))
        # optional fields, only written when provided
        values.extend([("TPA", str(self.tpa).lower())] if self.tpa else [])
        values.extend([("RUN_REF", runs_str)] if runs_str else [])
        values.extend([("MINGAPLENGTH", min_gap_length)] if min_gap_length else [])
        values.extend([("MOLECULETYPE", molecule_type)] if molecule_type else [])
        values.extend([("DESCRIPTION", description)] if description else [])

        if self.text_manifest:
            self._write_text_manifest(manifest_path, values)
        else:
            self._write_json_manifest(manifest_path, values)
        logging.info(f"Wrote manifest {manifest_path} for {message_str}")
        return manifest_path

    @staticmethod
    def _write_text_manifest(manifest_path: Path, values: list[tuple]) -> None:
        """Write a tab-separated webin-cli manifest (one 'KEY<TAB>value' per line)."""
        with open(manifest_path, "w") as outfile:
            for k, v in values:
                outfile.write(f"{k}\t{v}\n")

    @staticmethod
    def _write_json_manifest(manifest_path: Path, values: list[tuple]) -> None:
        """
        Write a JSON webin-cli manifest.
        Field names are lowercased; file fields (FASTA) are written as {"value": <path>}.
        """
        file_fields = {"FASTA"}
        manifest = {}
        for k, v in values:
            manifest[k.lower()] = {"value": str(v)} if k in file_fields else str(v)
        with open(manifest_path, "w") as outfile:
            json.dump(manifest, outfile, indent=2)
            outfile.write("\n")

    def write_manifests(self) -> list[Path]:
        """
        Write a manifest file for each assembly in the metadata table.
        Rows that cannot be processed (e.g. ambiguous sample, missing platform, missing assembly file)
        are logged and skipped.

        :return: paths of the manifest files written (or already existing, if not forcing),
            in the order of the metadata table rows. Skipped rows are not included.
        """
        manifest_paths = []
        for row in self.metadata:
            if row["Runs"]:
                sample_accessions = set()
                instruments = set()

                for run in row["Runs"].split(","):
                    # TODO in theory private/non-private state can be different for runs in co-assembly
                    ena_query = EnaQuery(run, self.private)
                    ena_metadata = ena_query.build_query()
                    sample_accessions.add(ena_metadata["sample_accession"])
                    instruments.add(ena_metadata["instrument_model"])

                # only one sample accession can be used for the assembly
                if len(sample_accessions) == 1:
                    sample_accession = sample_accessions.pop()
                elif row.get("Sample"):
                    sample_accession = row["Sample"]
                else:
                    logging.error(
                        f"Multiple samples found for runs {row['Runs']}: {sample_accessions}. "
                        f"Please specify a sample accession in the 'Sample' column of your table to resolve this. Skipping."
                    )
                    continue

                # Platform: explicit column takes precedence over what's derived from the runs
                platform = (
                    row["Platform"].split(",")
                    if row.get("Platform")
                    else sorted(instruments)
                )
                if not platform:
                    logging.error(
                        f"Could not determine platform for runs {row['Runs']}. Skipping."
                    )
                    continue

            else:
                if not row.get("Sample") or not row.get("Platform"):
                    logging.error(
                        "When no Runs are given, both 'Sample' and 'Platform' columns are required. Skipping."
                    )
                    continue
                sample_accession = row["Sample"]
                platform = row["Platform"].split(",")

            library = (row.get("Library") or METAGENOME).strip().lower()
            if library not in (METAGENOME, METATRANSCRIPTOME, CLONE_OR_ISOLATE):
                logging.error(
                    f"Invalid Library value '{row.get('Library')}' for sample {sample_accession}. "
                    f"Must be '{METAGENOME}' or '{METATRANSCRIPTOME}' or '{CLONE_OR_ISOLATE}'. Skipping."
                )
                continue

            runs_list = row["Runs"].split(",") if row["Runs"] else []
            manifest_path = self.generate_manifest(
                runs_list,
                sample_accession,
                platform,
                (row.get("Coverage") or "").strip(),
                row["Assembler"],
                row["Version"],
                Path(row["Filepath"]),
                library=library,
                min_gap_length=(row.get("MinGapLength") or "").strip(),
                molecule_type=(row.get("MoleculeType") or "").strip(),
                description=(row.get("Description") or "").strip(),
            )
            if manifest_path:
                manifest_paths.append(manifest_path)
        return manifest_paths

    # alias for convenience
    write = write_manifests


@click.command(help="Generate manifests for assembly uploads")
@click.version_option(__version__, message="assembly_uploader %(version)s")
@click.option(
    "--study",
    required=True,
    help="Raw reads study ID (used as a label for the upload directory)",
)
@click.option(
    "--data",
    type=click.Path(exists=True, dir_okay=False),
    required=False,
    help="Metadata TABLE - runs, coverage, assembler, version, filepath, and optionally sample",
)
@click.option(
    "--data-delimiter",
    required=False,
    default=",",
    help="Metadata table column delimiter (default: comma)",
)
@click.option(
    "--assembly_study",
    required=False,
    help="Pre-existing study ID to submit to if available. Must exist in the webin account.",
)
@click.option(
    "--force", is_flag=True, default=False, help="Overwrite all existing manifests"
)
@click.option(
    "--output-dir",
    type=click.Path(file_okay=False, dir_okay=True, writable=True),
    required=False,
    help="Path to output directory",
)
@click.option("--private", is_flag=True, default=False, help="Use flag if private")
@click.option(
    "--tpa",
    is_flag=True,
    default=False,
    help="Use this flag if the study is a third-party assembly. Default: False",
)
@click.option(
    "--test",
    is_flag=True,
    default=False,
    help="Use flag when submitting to the ENA TEST server (adds a timestamp to the assembly alias)",
)
@click.option(
    "--create-text-manifest",
    is_flag=True,
    default=False,
    help="Write legacy tab-separated text manifests (.manifest) instead of the default JSON manifests (.manifest.json)",
)
def main(
    study,
    assembly_study,
    data,
    data_delimiter,
    force,
    private,
    tpa,
    output_dir,
    test,
    create_text_manifest,
):

    gen_manifest = AssemblyManifestGenerator(
        study=study,
        assembly_study=assembly_study,
        assemblies_table=data,
        assemblies_table_delimiter=data_delimiter,
        force=force,
        private=private,
        tpa=tpa,
        output_dir=output_dir,
        test=test,
        text_manifest=create_text_manifest,
    )
    gen_manifest.write_manifests()
    logging.info("Completed")


if __name__ == "__main__":
    main()
