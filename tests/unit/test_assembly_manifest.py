import hashlib
import json
from datetime import datetime
from pathlib import Path

import responses

from assembly_uploader.assembly_manifest import AssemblyManifestGenerator
from assembly_uploader.constants import CLONE_OR_ISOLATE, METAGENOME, METATRANSCRIPTOME


def test_assembly_manifest(assemblies_metadata_csv, tmp_path, run_manifest_content):
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR4918394",
                "sample_accession": "SAMEA7687881",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )
    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        text_manifest=True,
        assemblies_table=assemblies_metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    )
    manifest_paths = assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    assert manifest_file.exists()
    assert manifest_paths == [
        manifest_file,
        tmp_path / Path("ERP125469_upload/fb038a4a2af0.manifest"),  # co-assembly row
    ]

    with manifest_file.open() as f:
        assert f.readlines() == run_manifest_content


def test_assembly_manifest_test(assemblies_metadata_tsv, tmp_path, monkeypatch):
    frozen_now = datetime(2026, 1, 1, 12, 0, 0)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen_now

    monkeypatch.setattr("assembly_uploader.assembly_manifest.datetime", FrozenDatetime)
    test_hash = hashlib.md5(frozen_now.isoformat().encode()).hexdigest()[:8]

    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR4918394",
                "sample_accession": "SAMEA7687881",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )
    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        text_manifest=True,
        assemblies_table=assemblies_metadata_tsv,
        assemblies_table_delimiter="\t",
        output_dir=tmp_path,
        tpa=True,
        test=True,
    )
    assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    assert manifest_file.exists()

    with manifest_file.open() as f:
        content = f.readlines()
    # assembly alias should have _hash in the end in test mode
    # first TSV row is sample-only (no runs), so alias uses sample accession as prefix
    # and RUN_REF is absent
    assert content == [
        "STUDY\tPRJ1\n",
        "SAMPLE\tSAMEA7687881\n",
        f"ASSEMBLYNAME\tSAMEA7687881_d41d8cd98f00_{test_hash}\n",
        f"ASSEMBLY_TYPE\tprimary {METAGENOME}\n",
        "COVERAGE\t20.0\n",
        "PROGRAM\tmetaSPADES v3.12.1\n",
        "PLATFORM\tDNBSEQ-G400\n",
        "FASTA\ttests/fixtures/ERR4918394.fasta.gz\n",
        "TPA\ttrue\n",
    ]


def test_assembly_manifest_library_column(tmp_path):
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR4918394",
                "sample_accession": "SAMEA7687881",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Library\n"
        "ERR4918394,20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,metatranscriptome\n"
    )
    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        text_manifest=True,
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    )
    assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    assert manifest_file.exists()

    with manifest_file.open() as f:
        content = f.readlines()
    # COVERAGE is only written for metagenome assemblies
    assert content == [
        "STUDY\tPRJ1\n",
        "SAMPLE\tSAMEA7687881\n",
        "ASSEMBLYNAME\tERR4918394_d41d8cd98f00\n",
        f"ASSEMBLY_TYPE\t{METATRANSCRIPTOME}\n",
        "PROGRAM\tmetaSPADES v3.12.1\n",
        "PLATFORM\tDNBSEQ-G400\n",
        "FASTA\ttests/fixtures/ERR4918394.fasta.gz\n",
        "TPA\ttrue\n",
        "RUN_REF\tERR4918394\n",
    ]


def test_assembly_manifest_multiple_platforms_explicit(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform\n"
        ',20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,"DNBSEQ-G400,ILLUMINA"\n'
    )

    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        text_manifest=True,
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    )
    assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    assert manifest_file.exists()

    with manifest_file.open() as f:
        content = f.readlines()
    # sample-only (no RUN_REF): COVERAGE still follows ASSEMBLY_TYPE
    assert content == [
        "STUDY\tPRJ1\n",
        "SAMPLE\tSAMEA7687881\n",
        "ASSEMBLYNAME\tSAMEA7687881_d41d8cd98f00\n",
        f"ASSEMBLY_TYPE\tprimary {METAGENOME}\n",
        "COVERAGE\t20.0\n",
        "PROGRAM\tmetaSPADES v3.12.1\n",
        "PLATFORM\tDNBSEQ-G400,ILLUMINA\n",
        "FASTA\ttests/fixtures/ERR4918394.fasta.gz\n",
        "TPA\ttrue\n",
    ]


def test_assembly_manifest_library_column_default(tmp_path, run_manifest_content):
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR4918394",
                "sample_accession": "SAMEA7687881",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath\n"
        "ERR4918394,20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz\n"
    )

    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        text_manifest=True,
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    )
    assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    assert manifest_file.exists()

    with manifest_file.open() as f:
        content = f.readlines()
    # no Library column -> defaults to metagenome
    assert content == run_manifest_content


def test_assembly_manifest_multiple_platforms_from_runs(tmp_path):
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR1111111",
                "sample_accession": "SAMEA1111111",
                "instrument_model": "ILLUMINA",
            }
        ],
    )
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR2222222",
                "sample_accession": "SAMEA1111111",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )

    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath\n"
        '"ERR1111111,ERR2222222",20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz\n'
    )

    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        text_manifest=True,
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    )
    assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    assert manifest_file.exists()

    with manifest_file.open() as f:
        content = f.readlines()
    # platforms from runs are sorted for deterministic output
    assert content == [
        "STUDY\tPRJ1\n",
        "SAMPLE\tSAMEA1111111\n",
        "ASSEMBLYNAME\tERR1111111_others_d41d8cd98f00\n",
        f"ASSEMBLY_TYPE\tprimary {METAGENOME}\n",
        "COVERAGE\t20.0\n",
        "PROGRAM\tmetaSPADES v3.12.1\n",
        "PLATFORM\tDNBSEQ-G400,ILLUMINA\n",
        "FASTA\ttests/fixtures/ERR4918394.fasta.gz\n",
        "TPA\ttrue\n",
        "RUN_REF\tERR1111111,ERR2222222\n",
    ]


def test_assembly_manifest_json_default(assemblies_metadata_csv, tmp_path):
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR4918394",
                "sample_accession": "SAMEA7687881",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )
    assembly_manifest_gen = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=assemblies_metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    )
    manifest_paths = assembly_manifest_gen.write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")
    assert manifest_paths == [
        manifest_file,
        tmp_path / Path("ERP125469_upload/fb038a4a2af0.manifest.json"),
    ]
    assert not (tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")).exists()

    with manifest_file.open() as f:
        manifest = json.load(f)
    assert list(manifest.items()) == [
        ("study", "PRJ1"),
        ("sample", "SAMEA7687881"),
        ("assemblyname", "ERR4918394_d41d8cd98f00"),
        ("assembly_type", f"primary {METAGENOME}"),
        ("coverage", "20.0"),
        ("program", "metaSPADES v3.12.1"),
        ("platform", "DNBSEQ-G400"),
        ("fasta", {"value": "tests/fixtures/ERR4918394.fasta.gz"}),
        ("tpa", "true"),
        ("run_ref", "ERR4918394"),
    ]


def test_assembly_manifest_json_metatranscriptome(tmp_path):
    responses.add(
        responses.POST,
        "https://www.ebi.ac.uk/ena/portal/api/search",
        json=[
            {
                "run_accession": "ERR4918394",
                "sample_accession": "SAMEA7687881",
                "instrument_model": "DNBSEQ-G400",
            }
        ],
    )
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Library\n"
        "ERR4918394,20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,metatranscriptome\n"
    )
    AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    ).write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")
    with manifest_file.open() as f:
        manifest = json.load(f)
    # no COVERAGE for metatranscriptomes; TPA is written for all assembly types
    assert list(manifest.items()) == [
        ("study", "PRJ1"),
        ("sample", "SAMEA7687881"),
        ("assemblyname", "ERR4918394_d41d8cd98f00"),
        ("assembly_type", METATRANSCRIPTOME),
        ("program", "metaSPADES v3.12.1"),
        ("platform", "DNBSEQ-G400"),
        ("fasta", {"value": "tests/fixtures/ERR4918394.fasta.gz"}),
        ("tpa", "true"),
        ("run_ref", "ERR4918394"),
    ]


def test_assembly_manifest_clone_or_isolate_json(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,Library\n"
        ",20.0,SPAdes,3.15.5,tests/fixtures/ERR4918394.fasta.gz,"
        "SAMEA7687881,DNBSEQ-G400,clone or isolate\n"
    )

    manifest_paths = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
    ).write_manifests()

    manifest_file = tmp_path / "ERP125469_upload/d41d8cd98f00.manifest.json"
    assert manifest_paths == [manifest_file]

    with manifest_file.open() as f:
        manifest = json.load(f)

    assert manifest["assembly_type"] == CLONE_OR_ISOLATE
    assert manifest["coverage"] == "20.0"


def test_assembly_manifest_metatranscriptome_without_coverage(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    # no Coverage column at all
    metadata_csv.write_text(
        "Runs,Assembler,Version,Filepath,Sample,Platform,Library\n"
        ",metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,DNBSEQ-G400,metatranscriptome\n"
    )
    manifest_paths = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    ).write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")
    assert manifest_paths == [manifest_file]
    with manifest_file.open() as f:
        manifest = json.load(f)
    assert list(manifest.items()) == [
        ("study", "PRJ1"),
        ("sample", "SAMEA7687881"),
        ("assemblyname", "SAMEA7687881_d41d8cd98f00"),
        ("assembly_type", METATRANSCRIPTOME),
        ("program", "metaSPADES v3.12.1"),
        ("platform", "DNBSEQ-G400"),
        ("fasta", {"value": "tests/fixtures/ERR4918394.fasta.gz"}),
        ("tpa", "true"),
    ]


def test_assembly_manifest_metatranscriptome_empty_coverage(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,Library\n"
        ",,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,DNBSEQ-G400,metatranscriptome\n"
    )
    manifest_paths = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    ).write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")
    assert manifest_paths == [manifest_file]
    with manifest_file.open() as f:
        manifest = json.load(f)
    assert list(manifest.items()) == [
        ("study", "PRJ1"),
        ("sample", "SAMEA7687881"),
        ("assemblyname", "SAMEA7687881_d41d8cd98f00"),
        ("assembly_type", METATRANSCRIPTOME),
        ("program", "metaSPADES v3.12.1"),
        ("platform", "DNBSEQ-G400"),
        ("fasta", {"value": "tests/fixtures/ERR4918394.fasta.gz"}),
        ("tpa", "true"),
    ]


def test_assembly_manifest_clone_or_isolate_text(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,Library\n"
        ",20.0,SPAdes,3.15.5,tests/fixtures/ERR4918394.fasta.gz,"
        "SAMEA7687881,DNBSEQ-G400,clone or isolate\n"
    )

    manifest_paths = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        text_manifest=True,
    ).write_manifests()

    manifest_file = tmp_path / "ERP125469_upload/d41d8cd98f00.manifest"
    assert manifest_paths == [manifest_file]

    assert manifest_file.read_text().splitlines() == [
        "STUDY\tPRJ1",
        "SAMPLE\tSAMEA7687881",
        "ASSEMBLYNAME\tSAMEA7687881_d41d8cd98f00",
        f"ASSEMBLY_TYPE\t{CLONE_OR_ISOLATE}",
        "COVERAGE\t20.0",
        "PROGRAM\tSPAdes v3.15.5",
        "PLATFORM\tDNBSEQ-G400",
        "FASTA\ttests/fixtures/ERR4918394.fasta.gz",
    ]


def test_assembly_manifest_metagenome_requires_coverage(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform\n"
        ",,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,DNBSEQ-G400\n"
    )
    manifest_paths = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    ).write_manifests()

    # metagenome row without coverage is skipped
    assert manifest_paths == []
    assert not (tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")).exists()


def test_assembly_manifest_clone_or_isolate_requires_coverage(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,Library\n"
        ",,SPAdes,3.15.5,tests/fixtures/ERR4918394.fasta.gz,"
        "SAMEA7687881,DNBSEQ-G400,clone or isolate\n"
    )

    manifest_paths = AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
    ).write_manifests()

    assert manifest_paths == []


def test_assembly_manifest_optional_fields_text(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,MinGapLength,MoleculeType,Description\n"
        ',20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,DNBSEQ-G400,10,genomic DNA,"My assembly, v1"\n'
    )
    AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=False,
        text_manifest=True,
    ).write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest")
    with manifest_file.open() as f:
        content = f.readlines()
    # optional fields go after FASTA; TPA is omitted when tpa=False
    assert content == [
        "STUDY\tPRJ1\n",
        "SAMPLE\tSAMEA7687881\n",
        "ASSEMBLYNAME\tSAMEA7687881_d41d8cd98f00\n",
        f"ASSEMBLY_TYPE\tprimary {METAGENOME}\n",
        "COVERAGE\t20.0\n",
        "PROGRAM\tmetaSPADES v3.12.1\n",
        "PLATFORM\tDNBSEQ-G400\n",
        "FASTA\ttests/fixtures/ERR4918394.fasta.gz\n",
        "MINGAPLENGTH\t10\n",
        "MOLECULETYPE\tgenomic DNA\n",
        "DESCRIPTION\tMy assembly, v1\n",
    ]


def test_assembly_manifest_optional_fields_json(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,MinGapLength,MoleculeType,Description\n"
        ",20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,DNBSEQ-G400,10,genomic DNA,My assembly\n"
    )
    AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    ).write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")
    with manifest_file.open() as f:
        manifest = json.load(f)
    # optional fields go after FASTA and TPA
    assert list(manifest.items()) == [
        ("study", "PRJ1"),
        ("sample", "SAMEA7687881"),
        ("assemblyname", "SAMEA7687881_d41d8cd98f00"),
        ("assembly_type", f"primary {METAGENOME}"),
        ("coverage", "20.0"),
        ("program", "metaSPADES v3.12.1"),
        ("platform", "DNBSEQ-G400"),
        ("fasta", {"value": "tests/fixtures/ERR4918394.fasta.gz"}),
        ("tpa", "true"),
        ("mingaplength", "10"),
        ("moleculetype", "genomic DNA"),
        ("description", "My assembly"),
    ]


def test_assembly_manifest_optional_fields_empty(tmp_path):
    metadata_csv = tmp_path / "metadata.csv"
    # columns present but empty -> fields are not written
    metadata_csv.write_text(
        "Runs,Coverage,Assembler,Version,Filepath,Sample,Platform,MinGapLength,MoleculeType,Description\n"
        ",20.0,metaSPADES,3.12.1,tests/fixtures/ERR4918394.fasta.gz,SAMEA7687881,DNBSEQ-G400,,,\n"
    )
    AssemblyManifestGenerator(
        study="ERP125469",
        assembly_study="PRJ1",
        assemblies_table=metadata_csv,
        assemblies_table_delimiter=",",
        output_dir=tmp_path,
        tpa=True,
    ).write_manifests()

    manifest_file = tmp_path / Path("ERP125469_upload/d41d8cd98f00.manifest.json")
    with manifest_file.open() as f:
        manifest = json.load(f)
    assert list(manifest.items()) == [
        ("study", "PRJ1"),
        ("sample", "SAMEA7687881"),
        ("assemblyname", "SAMEA7687881_d41d8cd98f00"),
        ("assembly_type", f"primary {METAGENOME}"),
        ("coverage", "20.0"),
        ("program", "metaSPADES v3.12.1"),
        ("platform", "DNBSEQ-G400"),
        ("fasta", {"value": "tests/fixtures/ERR4918394.fasta.gz"}),
        ("tpa", "true"),
    ]
