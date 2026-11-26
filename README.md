# CloudDoc — Cloud-Based Document Storage and Management System

**Course:** UCT512 — Cloud, Microservices and Application  
**Project type:** Individual academic project

CloudDoc is a lightweight document-management web application. Users can upload PDF and UTF-8 TXT files, browse and search their documents, preview them in a browser, download them, and delete them. The backend uses **FastAPI**, file metadata is stored in **SQLite**, and the actual file contents can be stored either on the local filesystem (development mode) or in a private **Amazon S3** bucket (cloud mode).

> **Security note:** This repository contains example configuration only. Never commit `.env`, AWS credentials, access-key CSV files, private documents, or a local database. The application is an academic prototype and does not implement user authentication or authorization; do not expose it publicly or use it for confidential documents.

## Features

- Upload PDF and UTF-8 TXT documents.
- Validate supported file types, basic PDF signature, empty files, text encoding, and configured maximum file size.
- Store the document bytes locally or in Amazon S3.
- Store document metadata and the storage object key in SQLite.
- List documents and search by filename.
- Preview PDF and TXT files in a new browser tab.
- Download documents and delete them from the selected storage backend.
- Drag-and-drop uploads, upload progress, and a responsive browser interface.
- Private S3 objects; the application does not require public bucket access.

## Architecture

```mermaid
flowchart TD
    U[User / Web Browser] -->|HTTP requests| F[FastAPI Backend]
    F -->|Metadata CRUD| D[(SQLite Database)]
    F -->|Boto3 SDK| S[(Private Amazon S3 Bucket)]
    F -->|Local mode| L[(Local File Storage)]
```

**Storage responsibilities:** Amazon S3 (or local disk in development mode) stores the actual PDF/TXT bytes. SQLite stores metadata such as the original filename, content type, file size, upload timestamp, storage backend, and S3 object key. SQLite remains on the machine running FastAPI in this project.

## Project structure

```text
CloudDoc_Project/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── storage.py
│   └── static/
│       ├── index.html
│       ├── style.css
│       └── script.js
├── data/
│   └── uploads/
│       └── .gitkeep
├── .env.example
├── .gitignore
├── PROJECT_NOTES.md
├── README.md
├── requirements.txt
└── run_local_mac.sh
```

## Requirements

- Python 3.10 or newer.
- macOS, Linux, or Windows with a compatible Python installation.
- An AWS account and a private S3 bucket only when using cloud mode.
- AWS CLI configured with an IAM identity restricted to the project bucket only, when using S3 mode.

## Run locally (no AWS account required)

From the project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Keep `STORAGE_BACKEND=local` in `.env` for local development. Start the server:

```bash
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. The interactive API documentation is available at <http://127.0.0.1:8000/docs>, and the health endpoint is <http://127.0.0.1:8000/api/health>.

On macOS, you can also run:

```bash
chmod +x run_local_mac.sh
./run_local_mac.sh
```

The startup script creates a virtual environment if needed, installs dependencies, creates `.env` from `.env.example` if it does not exist, and starts Uvicorn. Stop the server with `Control + C`.

Local-mode file bytes are written to `data/uploads/`; metadata is written to `data/clouddoc.db`. These runtime files are excluded from Git.

## Configure Amazon S3

The project can use S3 for the actual document objects. AWS usage and credits depend on the account plan, region, service pricing, and usage; check the AWS Billing console and current S3 pricing. Do not assume all usage is free. Do not upgrade an AWS account plan solely for this project without checking the implications.

### 1. Create a private bucket

1. Open Amazon S3 in the AWS Console.
2. Create a general-purpose bucket in the region you intend to use. The deployment used for the academic demonstration can use `ap-southeast-2` (Asia Pacific — Sydney); choose the same region in `.env`.
3. Bucket names must be globally unique. Use your own bucket name; do not copy a name from this README.
4. Keep **Block all public access** enabled.
5. Keep the default bucket encryption enabled.

CloudDoc does not need public-read access, bucket-wide administration, or public bucket policies.

### 2. Create a least-privilege IAM policy

Replace `YOUR_BUCKET_NAME` with the exact name of your bucket. Attach this customer-managed policy to a dedicated IAM identity used only for CloudDoc development:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListCloudDocBucket",
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME"
    },
    {
      "Sid": "ManageCloudDocObjects",
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:GetObject",
        "s3:DeleteObject"
      ],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/*"
    }
  ]
}
```

Use temporary role-based credentials when available. For a local academic development setup that uses an IAM access key, restrict its permissions to the bucket above, protect it, rotate it if exposed, and never commit it to this repository.

### 3. Configure AWS CLI credentials on your own machine

Install AWS CLI v2 and configure a named profile. The following command prompts for credentials locally; do not paste them into source files or chat:

```bash
aws configure --profile clouddoc
```

Enter your own access key, secret key, region, and `json` output format when prompted. The credentials are stored in the user's home directory under `~/.aws/`, outside this project.

Verify the identity:

```bash
aws sts get-caller-identity --profile clouddoc
```

Verify access to your bucket (an empty result is normal for an empty bucket):

```bash
aws s3 ls s3://YOUR_BUCKET_NAME --profile clouddoc --region ap-southeast-2
```

### 4. Switch the application to S3 mode

Edit your local `.env` file (not `.env.example`) and set:

```dotenv
STORAGE_BACKEND=s3
AWS_REGION=ap-southeast-2
S3_BUCKET_NAME=YOUR_BUCKET_NAME
AWS_PROFILE=clouddoc
DATABASE_PATH=data/clouddoc.db
LOCAL_STORAGE_DIR=data/uploads
MAX_UPLOAD_MB=10
```

Replace `YOUR_BUCKET_NAME` and set the region to the region in which your bucket was created. Do not add access keys or secret keys to `.env`. The Boto3 SDK reads the named AWS CLI profile.

Restart Uvicorn after changing `.env`. The dashboard should report **Amazon S3** as the storage mode. Upload a new small PDF or TXT file and confirm that an object appears in your S3 bucket.

> **Important:** Existing local-mode files are not automatically migrated to S3. Upload a fresh test file after switching to S3 mode. SQLite metadata remains on the machine running FastAPI, while S3 stores the actual document bytes.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Application health and active storage mode |
| `GET` | `/api/files` | List files; optional `?search=term` |
| `POST` | `/api/files` | Upload a PDF or TXT file (`multipart/form-data`, field `file`) |
| `GET` | `/api/files/{id}/view` | Preview a document inline in the browser |
| `GET` | `/api/files/{id}/download` | Download a document as an attachment |
| `DELETE` | `/api/files/{id}` | Delete a document from storage and remove its metadata |

## Demonstration checklist

1. Start CloudDoc and open the web interface.
2. Show whether the application is in Local or Amazon S3 storage mode.
3. Upload one small PDF and one UTF-8 TXT document.
4. Show the documents in the dashboard and search by filename.
5. In S3 mode, show the corresponding objects in the private S3 bucket.
6. Preview a PDF/TXT document from the dashboard.
7. Download a document and open the downloaded copy.
8. Delete a test document from the dashboard and confirm it is removed from S3.
9. Explain that SQLite stores metadata and S3 stores the actual document bytes.

## Scope and limitations

- This is a small individual academic prototype.
- No user registration, authentication, authorization, or multi-user isolation is implemented.
- Do not expose the application to the public internet or use it for confidential files without adding appropriate authentication, authorization, request protections, and a security review.
- Only PDF and UTF-8 TXT documents are supported; scanned-document OCR and summarization are outside the scope.
- The SQLite database is local to the server machine; it is not an AWS-managed database.
- The simplified project does not require EC2, Lambda, RDS, or paid AI APIs.

## Troubleshooting

**`ModuleNotFoundError`** — Activate the virtual environment and run `pip install -r requirements.txt`.

**`AccessDenied` from S3** — Confirm that the active AWS profile has the bucket-scoped `s3:ListBucket`, `s3:PutObject`, `s3:GetObject`, and `s3:DeleteObject` permissions, and that the bucket name and region are correct.

**`NoCredentialsError`** — Run `aws sts get-caller-identity --profile clouddoc` and verify that `AWS_PROFILE=clouddoc` in `.env` matches the configured profile.

**Bucket not found / wrong region** — Check the exact S3 bucket name and region in the AWS Console.

**Browser connection error** — Confirm Uvicorn is running and open `http://127.0.0.1:8000`; do not open `index.html` directly from Finder.
