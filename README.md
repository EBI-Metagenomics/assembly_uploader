# ENA Assembly uploader

Upload of "clone or isolate", metagenome and metatranscriptome assemblies to the [European Nucleotide Archive (ENA)](https://www.ebi.ac.uk/ena)

Pre-requisites:

- Metadata file. One per study. See `tests/fixtures/test_metadata.csv` for an example
- Compressed assembly fasta files in the locations defined in the metadata file

Set the following environmental variables with your webin details:

ENA_WEBIN

```bash
export ENA_WEBIN=Webin-0000
```

ENA_WEBIN_PASSWORD

```bash
export ENA_WEBIN_PASSWORD=password
```

## Installation

### Installation with conda (recommended)

```bash
conda install bioconda::assembly_uploader
```

### Installation with pip

```bash
pip install assembly-uploader
```

Additionally, you need to download [the webin-cli.jar](https://github.com/enasequence/webin-cli) from the [latest release](https://github.com/enasequence/webin-cli/releases).

## Usage

### From the command line

#### Register study and generate pre-upload files

**If you already have a registered study accession for your assembly files skip to step 3.**

#### Step 1: generate XML files for a new assembly study submission

This step will generate a folder `<STUDY>_upload` (created inside `--output-dir` if given, otherwise in the current directory) and a project XML and submission XML within it:

```bash
study_xmls
  --study STUDY         raw reads study ID
  --library LIBRARY     "clone or isolate", metagenome, metatranscriptome, or mixed (if study contains metagenomic and metatranscriptomic data)
  --center CENTER       center for upload e.g. EMG
  --hold HOLD           hold date (private) if it should be different from the provided study in format dd-mm-yyyy. Will inherit the release date of the raw read study if not
                        provided.
  --tpa                 use this flag if the study is a third party assembly. Default False
  --publication PUBLICATION
                        pubmed ID for connected publication if available
  --output-dir OUTPUT_DIR
                        directory in which the <STUDY>_upload folder is created, default: current directory
  --private             use flag if your data is private
  --test                use flag when submitting to the ENA TEST server (adds a timestamp to the study alias)
```

#### Step 2: submit the new assembly study to ENA

This step will submit the XML to ENA and generate a new assembly study accession identifier. Make sure to write down the newly generated study accession identifier!

> [!NOTE]
>
> We recommend first submitting the study to the ENA's TEST server using the `--test` argument. If no errors occur, then re-run the command **without** the `--test` argument for a live submission.
> For a test submission, also generate the study XMLs (Step 1) and manifests (Step 3) with `--test`, so that their aliases are unique and repeated test submissions do not collide.

```bash
submit_study
  --study STUDY         raw reads study ID
  --directory PATH      directory containing study XML
  --test                run test submission only
```

#### Step 3: make a manifest file for each assembly

> [!IMPORTANT]
> **Please read carefully before creating manifest files for co-assemblies:**
>
> 1. **Co-assemblies cannot be generated from a mix of private and public runs** - all runs used in a co-assembly must have the same privacy status (all private or all public).
> 2. **If your co-assembly was assembled from runs generated from multiple biological samples, you must first register a co-assembly sample** (see [ENA FAQ on co-assemblies](https://ena-docs.readthedocs.io/en/latest/faq/metagenomes.html#how-do-i-register-samples-for-co-assemblies)) and then specify it in the `Sample` column of your metadata CSV file.

This step will generate manifest files in the folder `<STUDY>_upload` (created inside `--output-dir` if given, otherwise in the current directory) for runs specified in the metadata file:

##### Metadata table

| Field          | Required    | Description                                                                                                                                                                                                                                                                                                                                                 |
|----------------|-------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `Runs`         | Conditional | Comma-separated and in quotes list of RUN accession(s), example "SRR1234" or "SRR1234,SRR5678". It is required if `Sample` and `Platform` are not specified.                                                                                                                                                                                                |
| `Coverage`     | Conditional | Reported coverage of the assembly. Required for "clone or isolate" and metagenomic assemblies only (Library = "clone or isolate" or Library = "metagenome").                                                                                                                                                                                                                                                       |
| `Assembler`    | Yes         | Name of the assembler used.                                                                                                                                                                                                                                                                                                                                 |
| `Version`      | Yes         | Version of the assembler used.                                                                                                                                                                                                                                                                                                                              |
| `Filepath`     | Yes         | Path to FASTA file with assembly.                                                                                                                                                                                                                                                                                                                           |
| `Sample`       | Conditional | Sample accession, example SAMN01234. Required if `Runs` are not specified.                                                                                                                                                                                                                                                                                  |
| `Platform`     | Conditional | Sequencing platform(s), example DNBSEQ-G400. Required if `Runs` are not specified. It can also be a comma-separated quoted list if more than one needed to be specified, example "DNBSEQ-G400,ILLUMINA". Check [ENA documentation](https://ena-docs.readthedocs.io/en/latest/submit/reads/webin-cli.html#permitted-values-for-platform) for accepted values |
| `Library`      | No          | Library strategy: "clone or isolate", metagenome or metatranscriptome. Default: metagenome                                                                                                                                                                                                                                                                                      |
| `MinGapLength` | No          | Minimum number of consecutive Ns to be treated as a gap (MINGAPLENGTH).                                                                                                                                                                                                                                                                                     |
| `MoleculeType` | No          | Molecule type (MOLECULETYPE): genomic DNA, genomic RNA or viral cRNA.                                                                                                                                                                                                                                                                                       |
| `Description`  | No          | Free-text description of the assembly (DESCRIPTION).                                                                                                                                                                                                                                                                                                        |

```bash
assembly_manifest
  --study STUDY         raw reads study ID
  --data DATA           metadata table
  --data-delimiter      DATA delimiter, default: comma
  --assembly_study ASSEMBLY_STUDY
                        pre-existing study ID to submit to if available. Must exist in the webin account
  --force               overwrite all existing manifests
  --output-dir OUTPUT_DIR
                        directory in which the <STUDY>_upload folder is created, default: current directory
  --private             use flag if your data is private
  --tpa                 use this flag if the study is a third party assembly. Default False
  --test                use this flag when submitting to the ENA TEST server (adds a timestamp to the assembly alias)
  --create-text-manifest
                        write legacy tab-separated text manifests (.manifest) instead of JSON
```

By default, manifests are written in webin-cli's JSON format as `<STUDY>_upload/<md5>.manifest.json`, for example:

```json
{
  "study": "PRJEB123456",
  "sample": "SAMEA123456",
  "assemblyname": "ERR123456_d41d8cd98f00",
  "assembly_type": "primary metagenome",
  "coverage": "20.0",
  "program": "metaSPADES v3.15.1",
  "platform": "Illumina HiSeq 2000",
  "fasta": {
    "value": "assembly.fasta.gz"
  },
  "tpa": "false",
  "run_ref": "ERR123456"
}
```

Use `--create-text-manifest` (or `text_manifest=True` in Python) to get the previous tab-separated `<md5>.manifest` files instead.

#### Step 4: upload assemblies

Once manifest files are generated, it is necessary to use ENA's [webin-cli](https://github.com/enasequence/webin-cli) resource to upload the "clone or isolate"/metagenome/metatranscriptome assemblies.
More information on ENA's webin-cli can be found [in the ENA docs](<https://ena-docs.readthedocs.io/en/latest/submit/general-guide/webin-cli.html>).

We recommend using a pre-installed [**webin_cli_handler**](https://github.com/EBI-Metagenomics/mgnify-pipelines-toolkit/blob/main/mgnify_pipelines_toolkit/ena/webin_cli_handler.py) script.

> [!NOTE]
>
> First, validate your submission with the `--mode validate`. \
> Second, upload to the ENA's TEST server using the `--test` flag (make sure you have submitted the study to the ENA's TEST server on Step 2 and generated the manifests with `--test` on Step 3).

Run live execution:

```bash
webin_cli_handler \
  --manifest *.manifest.json \
  --context genome/metatranscriptome \
  --mode submit \
  [--test]
```

If you do not have ena-webin-cli installed add the `--download-webin-cli` flag. The tool will be automatically downloaded. It requires a recent JAVA version to be able to work following [official repo](https://github.com/enasequence/webin-cli). \
If you want to use local Java .jar provide it with `--webin-cli-jar`.

Other options:

```bash
webin_cli_handler

  -h, --help            show this help message and exit
  -m, --manifest MANIFEST
                        Path to a single manifest file or a directory containing manifest files
  -o, --output-accessions OUTPUT_ACCESSIONS
                        File to write assigned accessions to (TSV, default: ena_accessions.tsv)
  -c, --context {genome,transcriptome,sequence,polysample,reads,taxrefset}
                        Submission type: genome, transcriptome, sequence, polysample, reads, taxrefset
  --mode {submit,validate}
                        submit or validate
  --test                Specify to use test server instead of live
  --input-dir INPUT_DIR
                        Path to the data files (FASTA, FASTQ or BAM) declared in the manifest file(s), required if manifest(s) reference file(s) that cannot be accessed from the execution directory
  --outdir OUTDIR       Base output directory for webin-cli files
  --download-webin-cli  Specify if you do not have ena-webin-cli installed
  --download-webin-cli-directory DOWNLOAD_WEBIN_CLI_DIRECTORY
                        Path to save webin-cli into
  --download-webin-cli-version DOWNLOAD_WEBIN_CLI_VERSION
                        Version of ena-webin-cli to download, default: latest
  --webin-cli-jar WEBIN_CLI_JAR
                        Path to pre-downloaded webin-cli.jar file to execute
  --retries RETRIES     Number of retry attempts (must be >= 1, default: 3)
  --retry-delay RETRY_DELAY
                        Initial retry delay in seconds (must be >= 0, default: 5)
  --java-heap-size-initial JAVA_HEAP_SIZE_INITIAL
                        Java initial heap size in GB (-Xms); only added when explicitly provided
  --java-heap-size-max JAVA_HEAP_SIZE_MAX
                        Java maximum heap size in GB (-Xmx); only added when explicitly provided
  --debug               Enable debug logging
  --resume              Resume previous webin_cli_handler run: skip aliases already present in accessions output file (submit mode only)

```

#### Optional step 5: publicly releasing a private study

```bash
release_study
  --study STUDY         study ID (e.g. of the assembly study)
  --xml_path XML_PATH   path to use for the release XML submission
  --test                run test submission only
```

### From a Python script

This `assembly_uploader` can also be used as a Python library, so that you can integrate the steps into another Python workflow or tool.

```python
from pathlib import Path

from assembly_uploader.study_xmls import StudyXMLGenerator, METAGENOME
from assembly_uploader.submit_study import submit_study
from assembly_uploader.assembly_manifest import AssemblyManifestGenerator

# Generate new assembly study XML files
StudyXMLGenerator(
    study="SRP272267",
    center_name="EMG",
    library=METAGENOME,
    tpa=True,
    output_dir=Path("my-study"),
).write()

# Submit new assembly study to ENA
new_study_accession = submit_study("SRP272267", is_test=True, directory=Path("my-study"))
print(f"My assembly study has the accession {new_study_accession}")

# Create manifest files for the assemblies to be uploaded
# This assumes you have a CSV file detailing the assemblies with their assembler and coverage metadata
# see tests/fixtures/test_metadata.csv for an example
manifest_paths = AssemblyManifestGenerator(
    study="SRP272267",
    assembly_study=new_study_accession,
    assemblies_table=Path("/path/to/my/assemblies.csv"),
    assemblies_table_delimiter=",",
    output_dir=Path("my-study"),
).write()
print(f"Manifests to submit with webin-cli: {manifest_paths}")
```

The ENA submission requires `webin-cli`, so follow [Step 4](#step-4-upload-assemblies) above.
(You could still call this from Python, e.g. with `subprocess.Popen`.)

Finally, you can also publicly release a private/embargoed/held study:

```python
from assembly_uploader.release_study import release_study
release_study("SRP272267")
```

## Development setup

Prerequisites: a functioning conda or pixi installation.

To install the assembly uploader codebase in "editable" mode:

```bash
conda env create -f requirements.yml
conda activate assemblyuploader
pip install -e '.[dev,test]'
pre-commit install
```

### Testing

```bash
pytest
```
